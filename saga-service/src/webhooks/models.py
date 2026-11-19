import uuid

from sqlalchemy import (Boolean, Column, DateTime, ForeignKey, Index, Integer, String,
    UniqueConstraint, Uuid, func, text)
from sqlalchemy.dialects.postgresql import JSONB

from src.tenants.models import TenantModel  # noqa: F401  foreign key target must be loaded
from src.utils.db import Base

class OutboxModel(Base):
    __tablename__ = "outbox_events"

    id = Column(Uuid, primary_key=True, default=uuid.uuid7)
    tenant_id = Column(Uuid, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)
    type = Column(String, nullable=False)
    payload = Column(JSONB, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    published_at = Column(DateTime(timezone=True))

    __table_args__ = (
        Index("ix_outbox_unpublished", created_at, postgresql_where=text("published_at IS NULL")),
    )

class EndpointModel(Base):
    __tablename__ = "webhook_endpoints"

    id = Column(Uuid, primary_key=True, default=uuid.uuid7)
    tenant_id = Column(Uuid, ForeignKey("tenants.id", ondelete="CASCADE"),
        nullable=False, index=True)
    url = Column(String, nullable=False)
    secret_encrypted = Column(String, nullable=False)
    event_types = Column(JSONB, nullable=False)
    active = Column(Boolean, nullable=False, default=True)  # delete = deactivate, history stays
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())

class DeliveryModel(Base):
    __tablename__ = "webhook_deliveries"

    id = Column(Uuid, primary_key=True, default=uuid.uuid7)
    tenant_id = Column(Uuid, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)
    endpoint_id = Column(Uuid, ForeignKey("webhook_endpoints.id"), nullable=False)
    event_id = Column(Uuid, ForeignKey("outbox_events.id"), nullable=False)
    status = Column(String, nullable=False, default="PENDING")
    attempts = Column(Integer, nullable=False, default=0)
    last_error = Column(String)
    next_attempt_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    queued_at = Column(DateTime(timezone=True))  # set while a message for it sits in rabbitmq
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())

    __table_args__ = (
        UniqueConstraint(endpoint_id, event_id, name="uq_delivery_endpoint_event"),
        Index("ix_deliveries_pending", next_attempt_at,
            postgresql_where=text("status = 'PENDING'")),
    )
