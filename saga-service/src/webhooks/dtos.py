from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, HttpUrl

EventType = Literal["saga.completed", "saga.compensated", "saga.compensation_failed"]
ALL_EVENTS = ["saga.completed", "saga.compensated", "saga.compensation_failed"]

class endpointSchema(BaseModel):
    url: HttpUrl
    event_types: list[EventType] = Field(default_factory=lambda: list(ALL_EVENTS), min_length=1)

class endpointResponse(BaseModel):
    id: UUID
    url: str
    event_types: list[str]
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)

class newEndpointResponse(endpointResponse):
    secret: str  # shown one time

class deliveryResponse(BaseModel):
    id: UUID
    endpoint_id: UUID
    event_id: UUID
    status: str
    attempts: int
    last_error: str | None
    next_attempt_at: datetime
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
