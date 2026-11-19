from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, status
from sqlalchemy.orm import Session

from src.sagas import controller
from src.sagas.dtos import (SagaStatus, attemptResponse, sagaDetailResponse, sagaListResponse,
    sagaResponse, sagaSchema)
from src.tenants.controller import current_tenant
from src.tenants.models import TenantModel
from src.utils.db import get_db

sagaRouter = APIRouter(prefix="/v1/sagas")

DB = Annotated[Session, Depends(get_db)]
Tenant = Annotated[TenantModel, Depends(current_tenant)]

@sagaRouter.post("", response_model=sagaResponse, status_code=status.HTTP_202_ACCEPTED)
def start_saga(body: sagaSchema, tenant: Tenant, db: DB,
    idempotency_key: Annotated[str, Header(min_length=1, max_length=200)]):
    return controller.start_saga(body, idempotency_key, tenant, db)

@sagaRouter.get("", response_model=sagaListResponse)
def list_sagas(tenant: Tenant, db: DB,
    saga_status: Annotated[SagaStatus | None, Query(alias="status")] = None,
    created_after: datetime | None = None, cursor: UUID | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20):
    return controller.list_sagas(tenant, db, saga_status, created_after, cursor, limit)

@sagaRouter.get("/{saga_id}", response_model=sagaDetailResponse)
def get_saga(saga_id: UUID, tenant: Tenant, db: DB):
    return controller.get_saga(saga_id, tenant, db)

@sagaRouter.get("/{saga_id}/timeline", response_model=list[attemptResponse])
def get_timeline(saga_id: UUID, tenant: Tenant, db: DB):
    return controller.get_timeline(saga_id, tenant, db)

@sagaRouter.post("/{saga_id}/retry", response_model=sagaDetailResponse,
    status_code=status.HTTP_202_ACCEPTED)
def retry_saga(saga_id: UUID, tenant: Tenant, db: DB):
    return controller.retry_saga(saga_id, tenant, db)
