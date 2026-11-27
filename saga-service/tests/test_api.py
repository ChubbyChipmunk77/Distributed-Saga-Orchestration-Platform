import pytest
from sqlalchemy.exc import OperationalError

from main import app
from src.utils.db import get_db
from src.utils.helper import backoff_seconds, sign
from src.utils.safe_http import parse_body
from tests.conftest import booking_definition, signup, start

def test_f6_f7_idempotent_start(client, tenant):
    start(client, tenant, key="k1")
    headers = {**tenant["headers"], "Idempotency-Key": "k1"}
    body = {"definition": "booking", "version": 1, "payload": {"user": 7}}
    first = client.post("/v1/sagas", headers=headers, json=body)
    second = client.post("/v1/sagas", headers=headers, json=body)
    assert first.json()["id"] == second.json()["id"]
    assert len(client.get("/v1/sagas", headers=headers).json()["items"]) == 1

    changed = client.post("/v1/sagas", headers=headers, json={**body, "payload": {"user": 8}})
    assert changed.status_code == 422
    assert changed.json()["error"]["code"] == "idempotency_key_reuse"
    assert changed.json()["error"]["request_id"] == changed.headers["X-Request-Id"]

def test_idempotency_key_is_required(client, tenant):
    response = client.post("/v1/sagas", headers=tenant["headers"],
        json={"definition": "booking", "version": 1})
    assert response.status_code == 422

def test_tenant_a_cannot_touch_tenant_b(client):
    owner, intruder = signup(client), signup(client)
    saga_id = start(client, owner)
    endpoint = client.post("/v1/webhook-endpoints", headers=owner["headers"],
        json={"url": "https://owner.test/hook"}).json()
    key_id = client.get("/v1/api-keys",
        headers={"Authorization": f"Bearer {owner['access_token']}"}).json()[0]["id"]

    headers = intruder["headers"]
    assert client.get(f"/v1/sagas/{saga_id}", headers=headers).status_code == 404
    assert client.get(f"/v1/sagas/{saga_id}/timeline", headers=headers).status_code == 404
    assert client.post(f"/v1/sagas/{saga_id}/retry", headers=headers).status_code == 404
    assert client.get("/v1/sagas", headers=headers).json()["items"] == []
    assert client.get("/v1/saga-definitions/booking/versions/1", headers=headers).status_code == 404
    assert client.get("/v1/webhook-endpoints", headers=headers).json() == []
    assert client.delete(f"/v1/webhook-endpoints/{endpoint['id']}",
        headers=headers).status_code == 404
    jwt_headers = {"Authorization": f"Bearer {intruder['access_token']}"}
    assert client.delete(f"/v1/api-keys/{key_id}", headers=jwt_headers).status_code == 404

def test_keys_revoke_and_leaked_key_cannot_make_keys(client, tenant):
    jwt_headers = {"Authorization": f"Bearer {tenant['access_token']}"}
    assert client.post("/v1/api-keys", headers=tenant["headers"]).status_code == 401
    wrong = {"Authorization": f"Bearer {tenant['api_key'][:-1]}x"}
    assert client.get("/v1/sagas", headers=wrong).status_code == 401

    key_id = client.get("/v1/api-keys", headers=jwt_headers).json()[0]["id"]
    client.delete(f"/v1/api-keys/{key_id}", headers=jwt_headers)
    assert client.get("/v1/sagas", headers=tenant["headers"]).status_code == 401

def test_signup_and_login(client):
    body = {"name": "A", "email": "a@a.dev", "password": "password123"}
    assert client.post("/auth/signup", json=body).status_code == 201
    assert client.post("/auth/signup", json=body).status_code == 409
    assert client.post("/auth/login", json=body).status_code == 200
    assert client.post("/auth/login", json={**body, "password": "nope"}).status_code == 401

def test_definition_is_immutable(client, tenant):
    url, body = "/v1/saga-definitions", booking_definition()
    assert client.post(url, headers=tenant["headers"], json=body).status_code == 201
    assert client.post(url, headers=tenant["headers"], json=body).status_code == 409

def test_cursor_pagination(client, tenant):
    ids = [start(client, tenant, key=f"k{n}") for n in range(5)]
    seen, cursor = [], None
    while True:
        params = {"limit": 2, **({"cursor": cursor} if cursor else {})}
        page = client.get("/v1/sagas", headers=tenant["headers"], params=params).json()
        seen += [item["id"] for item in page["items"]]
        cursor = page["next_cursor"]
        if not cursor:
            break
    assert seen == ids[::-1]

def test_f10_database_down_returns_503(client):
    class DeadSession:
        def query(self, *_):
            raise OperationalError("select", {}, Exception("connection refused"))

    app.dependency_overrides[get_db] = lambda: DeadSession()
    try:
        response = client.get("/v1/sagas", headers={"Authorization": "Bearer hm_live_a_b"})
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 503

def test_backoff_and_signature():
    assert [backoff_seconds(n, 0.5, 2, 3, False) for n in (1, 2, 3, 4)] == [0.5, 1, 2, 3]
    assert 0 <= backoff_seconds(3, 0.5, 2, 3, True) <= 2
    assert sign("s", b"{}", 100) == sign("s", b"{}", 100) != sign("other", b"{}", 100)

@pytest.mark.parametrize("raw", [b'{"a": 1e999}', b'{"a": NaN}', b'{"a": "\\u0000"}',
    b'{"a": "\\ud800"}', b"[1]", b"not json"])
def test_reply_the_database_would_refuse_is_dropped(raw):
    assert parse_body(raw) is None

def test_ordinary_words_are_not_mistaken_for_bad_numbers(client, tenant):
    assert parse_body(b'{"name": "NaNcy Infinity"}') == {"name": "NaNcy Infinity"}
    assert start(client, tenant)
    response = client.post("/v1/sagas", headers={**tenant["headers"], "Idempotency-Key": "n1"},
        json={"definition": "booking", "version": 1, "payload": {"name": "NaNcy"}})
    assert response.status_code == 202
