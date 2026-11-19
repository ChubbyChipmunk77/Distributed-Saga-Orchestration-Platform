import hmac
from datetime import datetime, timedelta, timezone
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Header, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from src.tenants.dtos import loginSchema, signupSchema
from src.tenants.models import ApiKeyModel, TenantModel
from src.utils.constants import API_KEY_PREFIX, DUMMY_HASH
from src.utils.db import get_db
from src.utils.errors import ApiError
from src.utils.helper import (create_access_token, decode_access_token, encrypt,
    get_password_hash, new_api_key, new_signing_secret, sha256, verify_password)
from src.utils.settings import settings

def issue_token(tenant: TenantModel) -> str:
    return create_access_token({"id": str(tenant.id)}, timedelta(minutes=settings.EXP_MIN))

def add_api_key(tenant_id: UUID, db: Session) -> tuple[ApiKeyModel, str]:
    full_key, prefix, key_hash = new_api_key()
    row = ApiKeyModel(tenant_id=tenant_id, prefix=prefix, key_hash=key_hash)
    db.add(row)
    return row, full_key

def signup(body: signupSchema, db: Session):
    signing_secret = new_signing_secret()
    tenant = TenantModel(name=body.name, email=body.email.lower(),
        hash_password=get_password_hash(body.password),
        signing_secret_encrypted=encrypt(signing_secret))
    db.add(tenant)
    try:
        # the unique constraint decides, two signups at the same moment cannot both win
        db.flush()
    except IntegrityError:
        db.rollback()
        raise ApiError(status.HTTP_409_CONFLICT, "email_taken", "Email already registered")

    _, full_key = add_api_key(tenant.id, db)
    db.commit()

    return {"access_token": issue_token(tenant), "api_key": full_key,
        "signing_secret": signing_secret}

def login(body: loginSchema, db: Session):
    tenant = db.query(TenantModel).filter(TenantModel.email == body.email.lower()).first()
    if not tenant:
        # same work for unknown email, so timing does not leak who is registered
        verify_password(body.password, DUMMY_HASH)
    if not tenant or not verify_password(body.password, tenant.hash_password):
        raise ApiError(status.HTTP_401_UNAUTHORIZED, "invalid_credentials", "Invalid credentials")
    return {"access_token": issue_token(tenant)}

def unauthorized() -> ApiError:
    return ApiError(status.HTTP_401_UNAUTHORIZED, "unauthorized", "Missing or invalid credentials",
        headers={"WWW-Authenticate": "Bearer"})

def tenant_from_jwt(token: str, db: Session) -> TenantModel:
    payload = decode_access_token(token)
    if not payload:
        raise unauthorized()
    try:
        tenant = db.get(TenantModel, UUID(payload.get("id", "")))
    except ValueError:
        raise unauthorized()
    if not tenant:
        raise unauthorized()
    return tenant

def tenant_from_api_key(token: str, db: Session) -> TenantModel:
    # format: hm_live_<prefix>_<secret>
    prefix, _, secret = token.removeprefix(API_KEY_PREFIX).partition("_")
    key = db.query(ApiKeyModel).filter(ApiKeyModel.prefix == prefix,
        ApiKeyModel.revoked_at.is_(None)).first()
    if not key or not hmac.compare_digest(key.key_hash, sha256(secret)):
        raise unauthorized()

    now = datetime.now(timezone.utc)
    # one write per minute is enough, no need to update the row on every request
    if not key.last_used_at or now - key.last_used_at > timedelta(minutes=1):
        key.last_used_at = now
        db.commit()
    return db.get(TenantModel, key.tenant_id)

def bearer_token(authorization: str | None) -> str:
    if not authorization or not authorization.startswith("Bearer "):
        raise unauthorized()
    return authorization.removeprefix("Bearer ").strip()

def current_tenant(db: Annotated[Session, Depends(get_db)],
    authorization: Annotated[str | None, Header()] = None) -> TenantModel:
    """API key (tenant backend) or login token (dashboard)."""
    token = bearer_token(authorization)
    if token.startswith(API_KEY_PREFIX):
        return tenant_from_api_key(token, db)
    return tenant_from_jwt(token, db)

def logged_in_tenant(db: Annotated[Session, Depends(get_db)],
    authorization: Annotated[str | None, Header()] = None) -> TenantModel:
    """Login token only. A leaked API key must not be able to create or revoke keys."""
    return tenant_from_jwt(bearer_token(authorization), db)

def list_api_keys(tenant: TenantModel, db: Session):
    return db.query(ApiKeyModel).filter(ApiKeyModel.tenant_id == tenant.id).order_by(
        ApiKeyModel.id.desc()).all()

def create_api_key(tenant: TenantModel, db: Session):
    row, full_key = add_api_key(tenant.id, db)
    db.commit()
    return {"id": row.id, "api_key": full_key}

def revoke_api_key(key_id: UUID, tenant: TenantModel, db: Session):
    key = db.query(ApiKeyModel).filter(ApiKeyModel.id == key_id,
        ApiKeyModel.tenant_id == tenant.id).first()
    if not key:
        raise ApiError(status.HTTP_404_NOT_FOUND, "not_found", "API key not found")
    if not key.revoked_at:
        key.revoked_at = datetime.now(timezone.utc)
        db.commit()
