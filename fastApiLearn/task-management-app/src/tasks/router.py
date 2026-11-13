from fastapi import APIRouter, status
from starlette.status import HTTP_204_NO_CONTENT
from src.tasks import controller
from src.tasks.dtos import taskResponse, taskSchema
from fastapi import Depends
from src.utils.db import get_db
from typing import Annotated
from sqlalchemy.orm import Session


taskRouter = APIRouter(prefix="/tasks")

@taskRouter.post("/create")
def create_tasks(body: taskSchema, db: Annotated[Session, Depends(get_db)]):
    return controller.create_tasks(body, db)

@taskRouter.get("/all_tasks")
def get_all_tasks(db: Annotated[Session, Depends(get_db)]):
    return controller.get_all_tasks(db)

@taskRouter.get("/one_task/{id}")
def get_one_task(id: int, db: Annotated[Session, Depends(get_db)]):
    return controller.get_one_task(id, db)

@taskRouter.put("/update_task/{id}")
def update_task(body: taskSchema, id: int, db: Annotated[Session, Depends(get_db)]):
    return controller.update_task(body, id, db)

@taskRouter.delete("/delete_task/{id}", status_code=HTTP_204_NO_CONTENT)
def delete_task(id:int, db: Annotated[Session, Depends(get_db)]):
    return controller.delete_task(id, db)
