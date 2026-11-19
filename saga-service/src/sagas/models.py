import uuid

from sqlalchemy import (Boolean, Column, DateTime, ForeignKey, Index, Integer, String,
    UniqueConstraint, Uuid, func, text)
from sqlalchemy.dialects.postgresql import JSONB

from src.definitions.models import DefinitionModel  # noqa: F401  foreign key target must be loaded
from src.utils.db import Base

class SagaModel(Base):
    __tablename__ = "sagas"

    id = Column(Uuid, primary_key=True, default=uuid.uuid7)
    tenant_id = Column(Uuid, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)
    definition_id = Column(Uuid, ForeignKey("saga_definitions.id"), nullable=False)
    status = Column(String, nullable=False)
    payload = Column(JSONB, nullable=False)
    idempotency_key = Column(String, nullable=False)
    request_hash = Column(String, nullable=False)

    lease_owner = Column(String)
    lease_expires_at = Column(DateTime(timezone=True))
    lease_version = Column(Integer, nullable=False, default=0)  # fencing token

    next_run_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    deadline_at = Column(DateTime(timezone=True), nullable=False)
    failure_reason = Column(String)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now(),
        onupdate=func.now())
    completed_at = Column(DateTime(timezone=True))

    __table_args__ = (
        UniqueConstraint(tenant_id, idempotency_key, name="uq_saga_tenant_idempotency"),
        # partial index: the claim query only looks at sagas that still have work
        Index("ix_sagas_runnable", next_run_at,
            postgresql_where=text("status IN ('PENDING','RUNNING','COMPENSATING')")),
        Index("ix_sagas_tenant_id_id", tenant_id, "id"),
    )

class StepModel(Base):
    __tablename__ = "saga_steps"

    saga_id = Column(Uuid, ForeignKey("sagas.id", ondelete="CASCADE"), primary_key=True)
    step_name = Column(String, primary_key=True)
    phase = Column(String, primary_key=True)  # action or compensation
    tenant_id = Column(Uuid, nullable=False)
    position = Column(Integer, nullable=False)
    status = Column(String, nullable=False)
    attempts = Column(Integer, nullable=False, default=0)
    in_doubt = Column(Boolean, nullable=False, default=False)
    response = Column(JSONB)
    last_http_status = Column(Integer)
    last_error = Column(String)
    started_at = Column(DateTime(timezone=True))
    finished_at = Column(DateTime(timezone=True))

class AttemptModel(Base):
    """Append only history. The app never updates or deletes these rows."""
    __tablename__ = "step_attempts"

    id = Column(Uuid, primary_key=True, default=uuid.uuid7)
    tenant_id = Column(Uuid, nullable=False)
    saga_id = Column(Uuid, ForeignKey("sagas.id", ondelete="CASCADE"), nullable=False, index=True)
    step_name = Column(String, nullable=False)
    phase = Column(String, nullable=False)
    attempt_no = Column(Integer, nullable=False)
    http_status = Column(Integer)
    error = Column(String)
    duration_ms = Column(Integer, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
