from asyncio.tasks import Task

from starlette.exceptions import HTTPException
from fastapi import status
from src.tasks.dtos import taskSchema, taskResponse
from sqlalchemy.orm import Session
from src.tasks.models  import TaskModel

def create_tasks(body: taskSchema, db: Session):
    data = body.model_dump()
    new_model = TaskModel(title=data["title"], 
        description=data["description"], is_completed=data["is_completed"])
    db.add(new_model)
    db.commit()
    db.refresh(new_model)
    return {
        "status": "Task created successfully",
        "data": new_model
    }

def get_all_tasks(db: Session):
    all_data = db.query(TaskModel).all()
    return {
        "status": "All data",
        "data": all_data
    }

def get_one_task(id: int, db: Session):
    task_orm = db.get(TaskModel, id)

    if not task_orm:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Resource {id} not found"
        )
    
    task_dto = taskResponse.model_validate(task_orm)
    task_dict = task_dto.model_dump()

    return {
        "status": "Task Found",
        "data": task_dict
    }

def update_task(body: taskSchema, id: int, db: Session):
    new_task = body.model_dump()
    task_orm = db.get(TaskModel, id)

    if not task_orm:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Task with id:{id} not found"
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

def delete_task(id: int, db: Session):
    task_orm = db.get(TaskModel, id)

    if not task_orm:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Task with id:{id} not found"
        )

    db.delete(task_orm)
    db.commit()
    