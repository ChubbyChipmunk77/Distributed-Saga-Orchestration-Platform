from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from src.definitions import controller
from src.definitions.dtos import definitionResponse, definitionSchema
from src.tenants.controller import current_tenant
from src.tenants.models import TenantModel
from src.utils.db import get_db

definitionRouter = APIRouter(prefix="/v1/saga-definitions")

DB = Annotated[Session, Depends(get_db)]
Tenant = Annotated[TenantModel, Depends(current_tenant)]

@definitionRouter.post("", response_model=definitionResponse, status_code=status.HTTP_201_CREATED)
def create_definition(body: definitionSchema, tenant: Tenant, db: DB):
    return controller.create_definition(body, tenant, db)

@definitionRouter.get("", response_model=list[definitionResponse])
def list_definitions(tenant: Tenant, db: DB):
    return controller.list_definitions(tenant, db)

@definitionRouter.get("/{name}/versions/{version}", response_model=definitionResponse)
def get_definition(name: str, version: int, tenant: Tenant, db: DB):
    return controller.get_definition(name, version, tenant, db)
