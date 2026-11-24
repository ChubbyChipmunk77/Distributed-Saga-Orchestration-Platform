from sqlalchemy import Column, DateTime, String, func
from sqlalchemy.dialects.postgresql import JSONB

from shared.db import Base

class EventModel(Base):
    __tablename__ = "webhook_events"

    event_id = Column(String, primary_key=True)  # the same event can arrive more than once
    type = Column(String, nullable=False)
    data = Column(JSONB, nullable=False)
    received_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
