"""Failure scenarios F1 to F13 from the spec."""
import time
from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import text

from src.engine import executor, state, worker
from src.sagas.models import SagaModel
from src.utils import safe_http
from src.utils.db import LocalSession, engine
from src.utils.settings import settings
from src.webhooks.models import OutboxModel
from tests.conftest import drain, start

def get(client, tenant, saga_id) -> dict:
    return client.get(f"/v1/sagas/{saga_id}", headers=tenant["headers"]).json()

def events() -> list[str]:
    with LocalSession() as db:
        return [event.type for event in db.query(OutboxModel).order_by(OutboxModel.id)]

def expire_leases():
    with engine.begin() as connection:
        connection.execute(text("UPDATE sagas SET lease_expires_at = now() - interval '1 second'"))

def test_happy_path(client, tenant, services):
    saga_id = start(client, tenant)
    drain()
    assert get(client, tenant, saga_id)["status"] == "COMPLETED"
    assert services.paths() == ["/flight/do", "/hotel/do", "/payment/do", "/confirm/do"]
    assert events() == ["saga.completed"]

def test_f1_timeout_is_retried_with_the_same_key(client, tenant, services):
    services.script["/payment/do"] = ["timeout", 200]
    saga_id = start(client, tenant)
    drain()
    keys = [headers["Idempotency-Key"] for path, headers, _ in services.calls
        if path == "/payment/do"]
    assert keys == [f"{saga_id}:payment_step:action"] * 2
    assert get(client, tenant, saga_id)["status"] == "COMPLETED"

def test_f2_crashed_worker_is_replaced_and_fenced_out(client, tenant, services):
    saga_id = start(client, tenant)
    old = worker.claim_saga("old-worker")
    call = executor.prepare(*old)  # IN_FLIGHT is committed, then the worker "dies"

    expire_leases()
    new = worker.claim_saga("new-worker")
    assert new[1] == old[1] + 1
    executor.run_saga(*new)

    # the old worker wakes up late with its answer: it must not be able to write
    with pytest.raises(state.LeaseLost):
        executor.record(*old, call, executor.Outcome.DEFINITIVE,
            safe_http.HttpResult(409), 1)

    saga = get(client, tenant, saga_id)
    assert saga["status"] == "COMPLETED"
    assert saga["steps"][0]["attempts"] == 2

def test_f3_business_failure_compensates_in_reverse(client, tenant, services):
    services.script["/payment/do"] = [409]
    saga_id = start(client, tenant)
    drain()
    assert services.paths() == ["/flight/do", "/hotel/do", "/payment/do",
        "/hotel/undo", "/flight/undo"]
    assert get(client, tenant, saga_id)["status"] == "COMPENSATED"
    assert events() == ["saga.compensated"]

def test_f4_in_doubt_step_is_also_compensated(client, tenant, services):
    services.script["/payment/do"] = ["timeout"]
    saga_id = start(client, tenant, max_attempts=2)
    drain()
    assert services.paths()[-3:] == ["/payment/undo", "/hotel/undo", "/flight/undo"]
    undo_body = services.calls[-3][2]
    assert b'"action_response":null' in undo_body
    assert get(client, tenant, saga_id)["status"] == "COMPENSATED"

def test_clear_no_after_a_timeout_still_compensates_that_step(client, tenant, services):
    # attempt 1 may have worked, so the 409 on attempt 2 does not prove nothing happened
    services.script["/payment/do"] = ["timeout", 409]
    start(client, tenant)
    drain()
    assert "/payment/undo" in services.paths()

def test_f5_compensation_failure_then_manual_retry(client, tenant, services):
    services.script["/payment/do"] = [409]
    services.script["/hotel/undo"] = [503]
    saga_id = start(client, tenant, max_attempts=3)
    drain()
    assert get(client, tenant, saga_id)["status"] == "COMPENSATION_FAILED"
    assert services.paths().count("/hotel/undo") == 3
    assert "/flight/undo" not in services.paths()
    assert events() == ["saga.compensation_failed"]

    services.script["/hotel/undo"] = [200]  # the operator fixed the hotel service
    url = f"/v1/sagas/{saga_id}/retry"
    assert client.post(url, headers=tenant["headers"]).status_code == 202
    assert client.post(url, headers=tenant["headers"]).status_code == 409
    drain()
    assert get(client, tenant, saga_id)["status"] == "COMPENSATED"
    timeline = client.get(f"/v1/sagas/{saga_id}/timeline", headers=tenant["headers"]).json()
    assert [a["http_status"] for a in timeline if a["step_name"] == "hotel_step"
        and a["phase"] == "compensation"] == [503, 503, 503, 200]

def test_f11_each_saga_is_claimed_once(client, tenant, services):
    ids = [start(client, tenant, key=f"order-{n}") for n in range(40)]
    with ThreadPoolExecutor(20) as pool:
        claims = [c for c in pool.map(lambda n: worker.claim_saga(f"w{n}"), range(80)) if c]
    claimed = [str(saga_id) for saga_id, _ in claims]
    assert len(claimed) == len(set(claimed))
    assert set(claimed) <= set(ids)

def test_many_workers_run_every_step_exactly_once(client, tenant, services):
    for n in range(50):
        start(client, tenant, key=f"order-{n}")
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(lambda _: drain(60), range(8)))
    keys = [headers["Idempotency-Key"] for _, headers, _ in services.calls]
    assert len(keys) == len(set(keys)) == 200

def test_f12_saga_timeout_starts_compensation(client, tenant, services):
    services.script["/hotel/do"] = ["timeout"]
    saga_id = start(client, tenant, timeout_s=1, max_attempts=10)
    worker.run_once()
    with engine.begin() as connection:
        connection.execute(text("UPDATE sagas SET deadline_at = now(), next_run_at = now()"))
    time.sleep(0.01)
    drain()
    saga = get(client, tenant, saga_id)
    assert saga["status"] == "COMPENSATED"
    assert saga["failure_reason"] == "saga timeout"
    assert services.paths()[-2:] == ["/hotel/undo", "/flight/undo"]

def test_f13_private_address_is_refused(client, tenant, monkeypatch):
    monkeypatch.setattr(settings, "DEV_MODE", False)
    definition = {"name": "evil", "version": 1, "steps": [{"name": "steal",
        "action": {"url": "https://127.0.0.1/admin"}}]}
    client.post("/v1/saga-definitions", headers=tenant["headers"], json=definition)
    saga_id = client.post("/v1/sagas", headers={**tenant["headers"], "Idempotency-Key": "e1"},
        json={"definition": "evil", "version": 1}).json()["id"]
    drain()
    saga = get(client, tenant, saga_id)
    assert saga["status"] == "COMPENSATED"
    assert "blocked" in saga["failure_reason"]
    with LocalSession() as db:
        assert db.query(SagaModel).count() == 1

@pytest.mark.parametrize("url", ["https://10.0.0.5/x", "https://169.254.169.254/latest",
    "https://[::1]/x", "https://[::ffff:127.0.0.1]/x", "https://localhost/x",
    "http://example.com/x"])
def test_ssrf_guard(monkeypatch, url):
    monkeypatch.setattr(settings, "DEV_MODE", False)
    with pytest.raises(safe_http.BlockedURL):
        safe_http.post(url, b"{}", {}, 1)
