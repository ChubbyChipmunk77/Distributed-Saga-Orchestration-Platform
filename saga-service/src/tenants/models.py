import uuid

from sqlalchemy import Column, DateTime, ForeignKey, String, Uuid, func

from src.utils.db import Base

class TenantModel(Base):
    __tablename__ = "tenants"

    id = Column(Uuid, primary_key=True, default=uuid.uuid7)
    name = Column(String, nullable=False)
    email = Column(String, nullable=False, unique=True)
    hash_password = Column(String, nullable=False)
    signing_secret_encrypted = Column(String, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())

class ApiKeyModel(Base):
    __tablename__ = "api_keys"

    id = Column(Uuid, primary_key=True, default=uuid.uuid7)
    tenant_id = Column(Uuid, ForeignKey("tenants.id", ondelete="CASCADE"),
        nullable=False, index=True)
    prefix = Column(String, nullable=False, unique=True)
    key_hash = Column(String, nullable=False)
    revoked_at = Column(DateTime(timezone=True))
    last_used_at = Column(DateTime(timezone=True))
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
