from fastapi import APIRouter, Depends, status
from typing import Annotated
from fastapi import Header
from fastapi.requests import Request
from sqlalchemy.orm import Session
from src.utils.db import get_db
from src.users.models import UserModel
from src.users.dtos import Token, userSchema, userResponseSchema, loginSchema
from src.users import controller

userRouter = APIRouter(prefix="/user")

@userRouter.post("/register", response_model=userResponseSchema, status_code=status.HTTP_201_CREATED)
def register_user(body: userSchema, db: Annotated[Session, Depends(get_db)]):
    return controller.register_user(body, db)

@userRouter.post("/login", response_model=Token, status_code=status.HTTP_200_OK)
def login_user(body: loginSchema, db: Annotated[Session, Depends(get_db)]):
    return controller.login_for_access_token(body, db)

@userRouter.get("/is_auth", response_model=userResponseSchema, status_code=status.HTTP_200_OK)
def is_authenticated(user: Annotated[userResponseSchema, Depends(controller.is_user_authenticated)]):
    return user
