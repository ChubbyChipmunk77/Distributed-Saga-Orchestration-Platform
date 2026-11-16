from datetime import datetime, timedelta
from fastapi.requests import Request
from sqlalchemy.orm import Session
from starlette.exceptions import HTTPException
from src.users.dtos import userResponseSchema, userSchema, loginSchema, Token
from src.users.models import UserModel
from fastapi import status, Header, Depends
from src.utils.helper import decode_access_token, get_password_hash, verify_password, create_access_token
from src.utils.constants import DUMMY_HASH
from src.utils.settings import settings
from typing import Annotated, Any
from src.utils.db import get_db

def register_user(body: userSchema, db: Session):
    username = db.query(UserModel).filter(UserModel.username == body.username).first()
    if username:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Username:{body.username} already taken"
        )

    email = db.query(UserModel).filter(UserModel.email == body.email).first()
    if email:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="email already exists"
        )

    hash_password = get_password_hash(body.password)
    new_user = UserModel(
        name=body.name,
        username=body.username,
        hash_password=hash_password,
        email=body.email
    )

    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    return new_user


def authenticate_user(body: loginSchema, db: Session):
    user = db.query(UserModel).filter(UserModel.username == body.username).first()

    if not user:
        verify_password(body.password, DUMMY_HASH)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials"
        )

    if not verify_password(body.password, user.hash_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials"
        )

    return user

def login_for_access_token(body: loginSchema, db: Session) -> Token: 
    user = authenticate_user(body, db)
    payload = {
        "id": str(user.id),
        "username": user.username
    }
    token = create_access_token(payload, timedelta(minutes=settings.EXP_MIN))
    return Token(
        access_token= token,
        token_type= "bearer"
    )
    
def is_user_authenticated(db: Annotated[Session,  Depends(get_db)],
    authorization: Annotated[str | None, Header()] = None) -> userResponseSchema:
    if not authorization:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Auth token not provided",
            headers={"WWW-Authenticate":
                            "Bearer"}
        )
    auth_token = authorization.removeprefix("Bearer").strip()
    payload = decode_access_token(auth_token)

    raw_user_id = payload.get("id")
    username = payload.get("username")

    if not raw_user_id or  not username:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token",
            headers={"WWW-Authenticate":
                            "Bearer"}
        )

    try:
        user_id = int(raw_user_id)
    except (ValueError, TypeError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = db.query(UserModel).filter(UserModel.id == user_id, 
        UserModel.username == username).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token",
            headers={"WWW-Authenticate": "Bearer"}
        )

    return userResponseSchema.model_validate(user)

    

    