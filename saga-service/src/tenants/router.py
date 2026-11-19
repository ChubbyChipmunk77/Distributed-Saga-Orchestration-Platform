from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from src.tenants import controller
from src.tenants.dtos import (Token, apiKeyResponse, loginSchema, newApiKeyResponse,
    signupResponse, signupSchema, tenantResponse)
from src.tenants.models import TenantModel
from src.utils.db import get_db

tenantRouter = APIRouter()

DB = Annotated[Session, Depends(get_db)]
LoggedIn = Annotated[TenantModel, Depends(controller.logged_in_tenant)]

@tenantRouter.post("/auth/signup", response_model=signupResponse,
    status_code=status.HTTP_201_CREATED)
def signup(body: signupSchema, db: DB):
    return controller.signup(body, db)

@tenantRouter.post("/auth/login", response_model=Token)
def login(body: loginSchema, db: DB):
    return controller.login(body, db)

@tenantRouter.get("/auth/me", response_model=tenantResponse)
def me(tenant: LoggedIn):
    return tenant

@tenantRouter.get("/v1/api-keys", response_model=list[apiKeyResponse])
def list_api_keys(tenant: LoggedIn, db: DB):
    return controller.list_api_keys(tenant, db)

@tenantRouter.post("/v1/api-keys", response_model=newApiKeyResponse,
    status_code=status.HTTP_201_CREATED)
def create_api_key(tenant: LoggedIn, db: DB):
    return controller.create_api_key(tenant, db)

@tenantRouter.delete("/v1/api-keys/{key_id}", status_code=status.HTTP_204_NO_CONTENT)
def revoke_api_key(key_id: UUID, tenant: LoggedIn, db: DB):
    controller.revoke_api_key(key_id, tenant, db)
