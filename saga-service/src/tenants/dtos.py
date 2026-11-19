from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

class signupSchema(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    email: str = Field(max_length=200, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    password: str = Field(min_length=8, max_length=128)

class loginSchema(BaseModel):
    email: str = Field(max_length=200)
    password: str = Field(max_length=128)

class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"

class signupResponse(Token):
    api_key: str  # shown one time
    signing_secret: str  # shown one time

class tenantResponse(BaseModel):
    id: UUID
    name: str
    email: str

    model_config = ConfigDict(from_attributes=True)

class apiKeyResponse(BaseModel):
    id: UUID
    prefix: str
    created_at: datetime
    last_used_at: datetime | None
    revoked_at: datetime | None

    model_config = ConfigDict(from_attributes=True)

class newApiKeyResponse(BaseModel):
    id: UUID
    api_key: str
