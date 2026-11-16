from datetime import date, datetime

from pydantic import ConfigDict, BaseModel

class userSchema(BaseModel):
    name: str
    username: str
    password: str
    email: str | None = None

class userResponseSchema(BaseModel):
    id: int
    name: str
    username: str

    model_config = ConfigDict(from_attributes=True)

class loginSchema(BaseModel):
    username: str
    password: str

class Token(BaseModel):
    access_token: str
    token_type: str

class jwtPayloadSchema(BaseModel):
    id: str
    username: str
    exp: datetime