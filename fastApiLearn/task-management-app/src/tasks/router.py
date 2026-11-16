from fastapi import APIRouter, status
from starlette.status import HTTP_204_NO_CONTENT
from src.tasks import controller
from src.tasks.dtos import taskResponse, taskSchema
from fastapi import Depends
from src.utils.db import get_db
from typing import Annotated
from sqlalchemy.orm import Session
from src.users.controller import is_user_authenticated
from src.users.models import UserModel
from src.users.dtos import userResponseSchema

taskRouter = APIRouter(
        prefix="/tasks",
        dependencies=[Depends(is_user_authenticated)]  #Protects ALL task routes
    )

@taskRouter.post("/create")
def create_tasks(body: taskSchema, db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[userResponseSchema, Depends(is_user_authenticated)]):
    return controller.create_tasks(body, db, current_user)

@taskRouter.get("/all_tasks")
def get_all_tasks(db: Annotated[Session, Depends(get_db)], 
    current_user: Annotated[userResponseSchema, Depends(is_user_authenticated)]):
    return controller.get_all_tasks(db, current_user)

@taskRouter.get("/one_task/{id}")
def get_one_task(id: int, db: Annotated[Session, Depends(get_db)], 
    current_user: Annotated[userResponseSchema, Depends(is_user_authenticated)]):
    return controller.get_one_task(id, db, current_user)

@taskRouter.put("/update_task/{id}")
def update_task(body: taskSchema, id: int, db: Annotated[Session, Depends(get_db)], 
    current_user: Annotated[userResponseSchema, Depends(is_user_authenticated)]):
    return controller.update_task(body, id, db, current_user)

@taskRouter.delete("/delete_task/{id}", status_code=HTTP_204_NO_CONTENT)
def delete_task(id:int, db: Annotated[Session, Depends(get_db)], 
    current_user: Annotated[userResponseSchema, Depends(is_user_authenticated)]):
    return controller.delete_task(id, db, current_user)
