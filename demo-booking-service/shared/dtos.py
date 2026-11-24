from typing import Literal

from pydantic import BaseModel, Field

class stepRequest(BaseModel):
    saga_id: str
    step: str
    payload: dict = Field(default_factory=dict)

class chaosSchema(BaseModel):
    mode: Literal["normal", "fail_clean", "slow", "commit_then_hang", "crash_after_commit",
        "flaky", "fail_undo"]
    flaky_percent: int = Field(default=50, ge=0, le=100)
