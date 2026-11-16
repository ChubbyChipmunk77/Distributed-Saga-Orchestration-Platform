from fastapi import FastAPI
from src.utils.db import Base, engine
from src.tasks.models import TaskModel
from src.tasks.router import taskRouter
from src.users.router import userRouter
from src.users.models import UserModel

Base.metadata.create_all(engine)

app = FastAPI(title="Task Management Application")
app.include_router(taskRouter)
app.include_router(userRouter)
