import uuid

from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, UniqueConstraint, Uuid, func
from sqlalchemy.dialects.postgresql import JSONB

from src.tenants.models import TenantModel  # noqa: F401  foreign key target must be loaded
from src.utils.db import Base

class DefinitionModel(Base):
    __tablename__ = "saga_definitions"

    id = Column(Uuid, primary_key=True, default=uuid.uuid7)
    tenant_id = Column(Uuid, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)
    name = Column(String, nullable=False)
    version = Column(Integer, nullable=False)
    spec = Column(JSONB, nullable=False)  # never updated, a change is a new version
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())

    __table_args__ = (
        UniqueConstraint(tenant_id, name, version, name="uq_definition_tenant_name_version"),
    )
