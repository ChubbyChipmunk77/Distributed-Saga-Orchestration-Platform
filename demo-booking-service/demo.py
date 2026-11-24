"""Headline demo. Needs Harmony, the demo services and seed.py: uv run python demo.py"""
import os
import signal
import time
import uuid

import httpx
from pydantic_settings import BaseSettings, SettingsConfigDict

class DemoSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    HARMONY_API_KEY: str

PORTS = {"flight": 8101, "hotel": 8102, "payment": 8103, "inventory": 8104}
FINAL = {"COMPLETED", "COMPENSATED", "COMPENSATION_FAILED"}

def chaos(service: str, mode: str):
    httpx.post(f"http://127.0.0.1:{PORTS[service]}/admin/chaos",
        json={"mode": mode}).raise_for_status()

def applied(service: str, saga_id: str) -> int:
    state = httpx.get(f"http://127.0.0.1:{PORTS[service]}/admin/state",
        params={"saga_id": saga_id}).json()
    return sum(b["status"] == "APPLIED" for b in state["bookings"])

def start(api: httpx.Client, definition: str = "travel_booking") -> str:
    response = api.post("/v1/sagas", headers={"Idempotency-Key": uuid.uuid4().hex},
        json={"definition": definition, "version": 1, "payload": {"customer": "c-42"}})
    response.raise_for_status()
    return response.json()["id"]

def wait(api: httpx.Client, saga_id: str, seconds: float = 90) -> dict:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        saga = api.get(f"/v1/sagas/{saga_id}").json()
        if saga["status"] in FINAL:
            return saga
        time.sleep(0.3)
    raise AssertionError(f"saga {saga_id} did not finish")

def check(title: str, saga: dict, status: str, expected: dict):
    actual = {service: applied(service, saga["id"]) for service in expected}
    assert saga["status"] == status, (title, saga["status"], saga["failure_reason"])
    assert actual == expected, (title, actual)
    print(f"PASS  {title}: {status}, live bookings {actual}")

def kill_engines():
    with open("../saga-service/.engine.pids") as file:
        for pid in file.read().split():
            os.kill(int(pid), signal.SIGKILL)

def main():
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    key = DemoSettings().HARMONY_API_KEY  # pyright: ignore[reportCallIssue]
    all_booked = {"flight": 1, "hotel": 1, "payment": 1}
    nothing = {"flight": 0, "hotel": 0, "payment": 0}

    with httpx.Client(base_url="http://127.0.0.1:8000",
        headers={"Authorization": f"Bearer {key}"}) as api:
        for service in PORTS:
            chaos(service, "normal")

        check("happy booking", wait(api, start(api)), "COMPLETED", all_booked)
        check("happy checkout", wait(api, start(api, "checkout")), "COMPLETED",
            {"inventory": 1, "payment": 1})

        chaos("payment", "commit_then_hang")
        check("charge saved, reply lost", wait(api, start(api)), "COMPLETED", all_booked)

        chaos("payment", "crash_after_commit")
        check("payment crashes after charge", wait(api, start(api)), "COMPLETED", all_booked)

        chaos("payment", "fail_clean")
        check("card declined", wait(api, start(api)), "COMPENSATED", nothing)

        chaos("payment", "slow")
        saga = wait(api, start(api))
        time.sleep(5)  # let the late charges arrive after the refund
        check("late charge after refund", saga, "COMPENSATED", nothing)

        chaos("payment", "fail_clean")
        chaos("hotel", "fail_undo")
        saga = wait(api, start(api))
        check("hotel undo broken", saga, "COMPENSATION_FAILED", {"hotel": 1, "payment": 0})
        chaos("hotel", "normal")
        api.post(f"/v1/sagas/{saga['id']}/retry").raise_for_status()
        check("operator retry", wait(api, saga["id"]), "COMPENSATED", nothing)

        chaos("payment", "commit_then_hang")
        saga_id = start(api)
        time.sleep(1)
        kill_engines()
        print("      killed every engine with SIGKILL, waiting for the lease to expire...")
        check("engine crash mid call", wait(api, saga_id), "COMPLETED", all_booked)

        chaos("payment", "normal")
        time.sleep(2)
        events = httpx.get("http://127.0.0.1:8105/events", params={"saga_id": saga_id}).json()
        assert [e["type"] for e in events] == ["saga.completed"], events
        print("PASS  signed webhook received one time")

if __name__ == "__main__":
    main()
