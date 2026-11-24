"""Creates the demo tenant, its definitions and its webhook. Harmony must be running."""
import os
import sys

import httpx

HARMONY = "http://127.0.0.1:8000"
EMAIL = "demo@harmony.dev"
PASSWORD = "demo-password-123"  # local demo account only

def step(name: str, port: int, path: str, action: str, undo: str | None = None) -> dict:
    def call(verb: str) -> dict:
        return {"url": f"http://127.0.0.1:{port}/{path}/{verb}", "timeout_ms": 2000,
            # the retry window must be longer than a service restart
            "retry": {"max_attempts": 8, "initial_backoff_ms": 1000, "max_backoff_ms": 5000}}

    return {"name": name, "action": call(action), "compensation": call(undo) if undo else None}

DEFINITIONS = [
    {"name": "travel_booking", "version": 1, "saga_timeout_s": 120, "steps": [
        step("reserve_flight", 8101, "flight", "reserve", "release"),
        step("reserve_hotel", 8102, "hotel", "reserve", "release"),
        step("charge_payment", 8103, "payment", "charge", "refund"),
        step("confirm_booking", 8105, "booking", "confirm"),
    ]},
    {"name": "checkout", "version": 1, "saga_timeout_s": 120, "steps": [
        step("reserve_stock", 8104, "inventory", "reserve", "release"),
        step("charge_payment", 8103, "payment", "charge", "refund"),
        step("confirm_order", 8105, "booking", "confirm"),
    ]},
]

def main():
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    with httpx.Client(base_url=HARMONY, timeout=10) as client:
        response = client.post("/auth/signup",
            json={"name": "Demo Travels", "email": EMAIL, "password": PASSWORD})
        if response.status_code == 409:
            if os.path.exists(".env"):
                print("demo tenant already seeded")
                return
            sys.exit("Demo tenant exists but .env is gone. Reset: docker compose down -v")
        response.raise_for_status()
        account = response.json()
        headers = {"Authorization": f"Bearer {account['api_key']}"}

        for definition in DEFINITIONS:
            client.post("/v1/saga-definitions", headers=headers, json=definition).raise_for_status()
        webhook = client.post("/v1/webhook-endpoints", headers=headers,
            json={"url": "http://127.0.0.1:8105/webhooks/harmony"})
        webhook.raise_for_status()

    with open(".env", "w") as file:
        file.write(f"HARMONY_API_KEY={account['api_key']}\n"
            f"SIGNING_SECRET={account['signing_secret']}\n"
            f"WEBHOOK_SECRET={webhook.json()['secret']}\n")
    print(f"seeded. dashboard login: {EMAIL} / {PASSWORD}")

if __name__ == "__main__":
    main()
