from fastapi import FastAPI
from src.utils.db import Base, engine
from src.tasks.models import TaskModel
from src.tasks.router import taskRouter

Base.metadata.create_all(engine)

app = FastAPI(title="Task Management Application")
app.include_router(taskRouter)
