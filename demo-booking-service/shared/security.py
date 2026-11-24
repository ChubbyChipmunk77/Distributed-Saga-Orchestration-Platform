import hashlib
import hmac
import time

from fastapi import HTTPException, Request, status

from shared.settings import get_settings

MAX_AGE_SECONDS = 300

def check_signature(secret: str, header: str, raw_body: bytes) -> bool:
    try:
        parts = dict(item.split("=", 1) for item in header.split(","))
        timestamp = int(parts["t"])
    except (ValueError, KeyError):
        return False
    if not secret or abs(time.time() - timestamp) > MAX_AGE_SECONDS:
        return False
    expected = hmac.new(secret.encode(), f"{timestamp}.".encode() + raw_body,
        hashlib.sha256).hexdigest()
    # compare_digest takes the same time for right and wrong values
    return hmac.compare_digest(expected.encode(), parts.get("v1", "").encode())

async def require_signature(request: Request, secret: str) -> None:
    header = request.headers.get("Harmony-Signature", "")
    if not check_signature(secret, header, await request.body()):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Bad signature")

async def signed_step_call(request: Request) -> None:
    await require_signature(request, get_settings().SIGNING_SECRET)

async def signed_webhook(request: Request) -> None:
    await require_signature(request, get_settings().WEBHOOK_SECRET)
