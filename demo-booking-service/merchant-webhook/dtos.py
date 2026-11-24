from pydantic import BaseModel

class eventSchema(BaseModel):
    id: str
    type: str
    data: dict
