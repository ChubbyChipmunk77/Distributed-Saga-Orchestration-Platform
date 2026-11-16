import jwt
from jwt.exceptions import ExpiredSignatureError, InvalidTokenError
from fastapi import status
from starlette.exceptions import HTTPException
from pwdlib import PasswordHash
from datetime import date, datetime, timedelta, timezone
from src.utils.settings import settings

password_hash = PasswordHash.recommended()

def verify_password(plain_password, hashed_password):
    return password_hash.verify(plain_password, hashed_password)

def get_password_hash(password):
    return password_hash.hash(password)

def create_access_token(payload: dict, expires_delta: timedelta | None = None):
    to_encode = payload.copy()
    expire = datetime.now(timezone.utc) + (expires_delta or timedelta(minutes=15))
    to_encode.update({"exp": expire.timestamp()})
    return jwt.encode(to_encode, settings.SECRET_KEY, settings.ALGORITHM)

def decode_access_token(auth_token: str) -> dict:
    try:    
        jwt_payload = jwt.decode(auth_token, settings.SECRET_KEY, settings.ALGORITHM)
        return jwt_payload
    except ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token expired",
            headers={"WWW-Authenticate": "Bearer"}
        )
    except InvalidTokenError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token",
            headers={"WWW-Authenticate": "Bearer"}
        )