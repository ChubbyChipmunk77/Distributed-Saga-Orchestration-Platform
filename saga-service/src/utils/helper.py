import hashlib
import hmac
import json
import random
import secrets
import time
from datetime import datetime, timedelta, timezone

import jwt
from cryptography.fernet import Fernet
from pwdlib import PasswordHash

from src.utils.settings import settings

password_hash = PasswordHash.recommended()
fernet = Fernet(settings.ENCRYPTION_KEY)

def verify_password(plain_password: str, hashed_password: str) -> bool:
    return password_hash.verify(plain_password, hashed_password)

def get_password_hash(password: str) -> str:
    return password_hash.hash(password)

def create_access_token(payload: dict, expires_delta: timedelta) -> str:
    to_encode = payload.copy()
    to_encode.update({"exp": datetime.now(timezone.utc) + expires_delta})
    return jwt.encode(to_encode, settings.SECRET_KEY, settings.ALGORITHM)

def decode_access_token(auth_token: str) -> dict | None:
    try:
        return jwt.decode(auth_token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
    except jwt.InvalidTokenError:
        return None

def sha256(value: str | bytes) -> str:
    if isinstance(value, str):
        value = value.encode()
    return hashlib.sha256(value).hexdigest()

def new_api_key() -> tuple[str, str, str]:
    """Returns (full key shown one time, public prefix, hash of the secret part)."""
    prefix = secrets.token_hex(6)
    secret = secrets.token_urlsafe(32)
    return f"hm_live_{prefix}_{secret}", prefix, sha256(secret)

def new_signing_secret() -> str:
    return "whsec_" + secrets.token_urlsafe(32)

def encrypt(value: str) -> str:
    return fernet.encrypt(value.encode()).decode()

def decrypt(value: str) -> str:
    return fernet.decrypt(value.encode()).decode()

def sign(secret: str, raw_body: bytes, timestamp: int | None = None) -> str:
    timestamp = timestamp or int(time.time())
    message = f"{timestamp}.".encode() + raw_body
    digest = hmac.new(secret.encode(), message, hashlib.sha256).hexdigest()
    return f"t={timestamp},v1={digest}"

def canonical_json(data: object) -> bytes:
    return json.dumps(data, sort_keys=True, separators=(",", ":")).encode()

def is_storable(data: object) -> bool:
    """PostgreSQL JSONB refuses NaN, Infinity, \\u0000 and half unicode characters."""
    try:
        text = json.dumps(data, allow_nan=False, ensure_ascii=False)
        text.encode()
    except (ValueError, RecursionError):
        return False
    return "\\u0000" not in text

def backoff_seconds(attempt: int, initial: float, multiplier: float,
    maximum: float, jitter: bool) -> float:
    delay = min(maximum, initial * multiplier ** (attempt - 1))
    # full jitter: spreads retries out so a recovering service is not hit all at once
    return random.uniform(0, delay) if jitter else delay
