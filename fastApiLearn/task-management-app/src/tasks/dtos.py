from pydantic import BaseModel
from pydantic import ConfigDict

class taskSchema(BaseModel):
    title: str
    description: str
    is_completed: bool = False

class taskResponse(BaseModel):
    id: int
    title: str
    description: str
    is_completed: bool

    model_config = ConfigDict(from_attributes=True)