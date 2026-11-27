"""Tests use a real PostgreSQL (harmony_test) and RabbitMQ: docker compose up -d --wait"""
import os

os.environ["DB_CONNECTION"] = "postgresql+psycopg://harmony:harmony@127.0.0.1:5432/harmony_test"
os.environ["WEBHOOK_QUEUE"] = "harmony.test.webhooks"
os.environ["DEV_MODE"] = "true"

import uuid

import pytest
from fastapi.testclient import TestClient

from main import app
from src.engine import worker
from src.sagas.dtos import ACTIVE
from src.sagas.models import SagaModel
from src.utils import safe_http
from src.utils.db import Base, LocalSession, engine

@pytest.fixture(scope="session", autouse=True)
def schema():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield

@pytest.fixture(autouse=True)
def clean_tables(schema):
    with engine.begin() as connection:
        for table in reversed(Base.metadata.sorted_tables):
            connection.execute(table.delete())

@pytest.fixture
def client():
    return TestClient(app)

def signup(client: TestClient) -> dict:
    body = client.post("/auth/signup", json={"name": "Acme",
        "email": f"{uuid.uuid4().hex}@acme.dev", "password": "password123"}).json()
    return {**body, "headers": {"Authorization": f"Bearer {body['api_key']}"}}

@pytest.fixture
def tenant(client):
    return signup(client)

class FakeTenant:
    """Stands in for the tenant services. script[path] is a list of replies, the last repeats."""
    def __init__(self):
        self.script = {}
        self.calls = []

    def post(self, url, body, headers, timeout, method="POST"):
        path = url.split(".test", 1)[1]
        self.calls.append((path, headers, body))
        replies = self.script.get(path, [200])
        reply = replies.pop(0) if len(replies) > 1 else replies[0]
        if reply == "timeout":
            return safe_http.HttpResult(None, error="timeout")
        return safe_http.HttpResult(reply, {"path": path})

    def paths(self):
        return [call[0] for call in self.calls]

@pytest.fixture
def services(monkeypatch):
    fake = FakeTenant()
    monkeypatch.setattr(safe_http, "post", fake.post)
    return fake

def booking_definition(max_attempts: int = 3, timeout_s: int = 60) -> dict:
    def call(path):
        return {"url": f"http://tenant.test{path}", "retry": {"max_attempts": max_attempts,
            "initial_backoff_ms": 50, "max_backoff_ms": 100}}

    steps = [{"name": f"{name}_step", "action": call(f"/{name}/do"),
        "compensation": call(f"/{name}/undo")} for name in ("flight", "hotel", "payment")]
    steps.append({"name": "confirm_step", "action": call("/confirm/do")})
    return {"name": "booking", "version": 1, "saga_timeout_s": timeout_s, "steps": steps}

def start(client, tenant, key: str = "order-1", **definition_options) -> str:
    client.post("/v1/saga-definitions", headers=tenant["headers"],
        json=booking_definition(**definition_options))
    response = client.post("/v1/sagas", headers={**tenant["headers"], "Idempotency-Key": key},
        json={"definition": "booking", "version": 1, "payload": {"user": 7}})
    assert response.status_code == 202, response.text
    return response.json()["id"]

def drain(limit_seconds: float = 10) -> None:
    """Run the engine until no saga has work left."""
    import time
    end = time.monotonic() + limit_seconds
    while time.monotonic() < end:
        if worker.run_once():
            continue
        with LocalSession() as db:
            if not db.query(SagaModel).filter(SagaModel.status.in_(ACTIVE)).count():
                return
        time.sleep(0.02)
    raise AssertionError("sagas are stuck")
