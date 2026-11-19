from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, model_validator

class retryPolicy(BaseModel):
    max_attempts: int = Field(default=3, ge=1, le=10)
    initial_backoff_ms: int = Field(default=500, ge=50)
    backoff_multiplier: float = Field(default=2.0, ge=1.0, le=10)
    max_backoff_ms: int = Field(default=30_000, ge=100, le=3_600_000)
    jitter: bool = True

class httpCall(BaseModel):
    method: Literal["POST", "PUT", "PATCH", "DELETE"] = "POST"
    url: HttpUrl
    timeout_ms: int = Field(default=5_000, ge=100, le=60_000)
    retry: retryPolicy = Field(default_factory=retryPolicy)

class stepSchema(BaseModel):
    name: str = Field(pattern=r"^[a-z][a-z0-9_]{1,63}$")
    action: httpCall
    compensation: httpCall | None = None  # None only for a step that never needs undo

class definitionSchema(BaseModel):
    name: str = Field(pattern=r"^[a-z][a-z0-9_\-]{1,63}$")
    version: int = Field(ge=1, le=1_000_000)
    description: str | None = Field(default=None, max_length=500)
    saga_timeout_s: int = Field(default=300, ge=1, le=86_400)
    steps: list[stepSchema] = Field(min_length=1, max_length=20)

    @model_validator(mode="after")
    def step_names_unique(self):
        names = [step.name for step in self.steps]
        if len(names) != len(set(names)):
            raise ValueError("step names must be unique")
        return self

class definitionResponse(BaseModel):
    id: UUID
    name: str
    version: int
    spec: dict
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
