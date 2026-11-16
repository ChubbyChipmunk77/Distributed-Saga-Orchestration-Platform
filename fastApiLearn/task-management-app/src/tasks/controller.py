from asyncio.tasks import Task

from starlette.exceptions import HTTPException
from fastapi import status
from src.tasks.dtos import taskSchema, taskResponse
from sqlalchemy.orm import Session
from src.tasks.models import TaskModel
from src.users.dtos import userResponseSchema

def create_tasks(body: taskSchema, db: Session, current_user: userResponseSchema):
    data = body.model_dump()
    new_model = TaskModel(title=data["title"],
        description=data["description"], is_completed=data["is_completed"],
        user_id=current_user.id)
    db.add(new_model)
    db.commit()
    db.refresh(new_model)
    return {
        "status": "Task created successfully",
        "data": new_model
    }

def get_all_tasks(db: Session, current_user: userResponseSchema):
    all_data = db.query(TaskModel).filter(TaskModel.user_id == current_user.id).all()
    return {
        "status": "All data",
        "data": all_data
    }

def get_one_task(id: int, db: Session, current_user: userResponseSchema):
    task_orm:TaskModel = db.get(TaskModel, id)

    if not task_orm:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Resource {id} not found"
        )

    if id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No task found with id:{id}"
        )

    task_dto = taskResponse.model_validate(task_orm)
    task_dict = task_dto.model_dump()

    return {
        "status": "Task Found",
        "data": task_dict
    }

def update_task(body: taskSchema, id: int, db: Session, current_user: userResponseSchema):
    new_task = body.model_dump()
    task_orm = db.get(TaskModel, id)

    if not task_orm:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Task with id:{id} not found"
        )

    if id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No task found with id:{id}"
        )

    for Item, Value in new_task.items():
        setattr(task_orm, Item, Value)

    db.add(task_orm)
    db.commit()
    db.refresh(task_orm)

    task_dto = taskResponse.model_validate(task_orm)
    task_dict = task_dto.model_dump()

    return {
        "status": "Update successfull",
        "data": task_dict
    }

def delete_task(id: int, db: Session, current_user: userResponseSchema):
    task_orm = db.get(TaskModel, id)

    if not task_orm:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Task with id:{id} not found"
        )

    if id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No task found with id:{id}"
        )

    db.delete(task_orm)
    db.commit()
