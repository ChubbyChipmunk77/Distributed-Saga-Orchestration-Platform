from datetime import datetime
from enum import StrEnum
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from src.utils.constants import MAX_PAYLOAD_BYTES
from src.utils.helper import canonical_json, is_storable

class SagaStatus(StrEnum):
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    COMPENSATING = "COMPENSATING"
    COMPENSATED = "COMPENSATED"
    COMPENSATION_FAILED = "COMPENSATION_FAILED"

ACTIVE = [SagaStatus.PENDING, SagaStatus.RUNNING, SagaStatus.COMPENSATING]

class StepStatus(StrEnum):
    PENDING = "PENDING"
    IN_FLIGHT = "IN_FLIGHT"
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"
    SKIPPED = "SKIPPED"

class Phase(StrEnum):
    ACTION = "action"
    COMPENSATION = "compensation"

class sagaSchema(BaseModel):
    definition: str
    version: int
    payload: dict = Field(default_factory=dict)

    @field_validator("payload")
    @classmethod
    def payload_is_storable(cls, value: dict) -> dict:
        if not is_storable(value):
            raise ValueError("payload has characters or numbers that cannot be stored")
        if len(canonical_json(value)) > MAX_PAYLOAD_BYTES:
            raise ValueError("payload is larger than 64 KB")
        return value

class stepResponse(BaseModel):
    step_name: str
    phase: Phase
    position: int
    status: StepStatus
    attempts: int
    in_doubt: bool
    response: dict | None
    last_http_status: int | None
    last_error: str | None

    model_config = ConfigDict(from_attributes=True)

class sagaResponse(BaseModel):
    id: UUID
    definition: str
    version: int
    status: SagaStatus
    failure_reason: str | None
    created_at: datetime
    completed_at: datetime | None

class sagaDetailResponse(sagaResponse):
    steps: list[stepResponse]

class sagaListResponse(BaseModel):
    items: list[sagaResponse]
    next_cursor: UUID | None

class attemptResponse(BaseModel):
    step_name: str
    phase: Phase
    attempt_no: int
    http_status: int | None
    error: str | None
    duration_ms: int
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
