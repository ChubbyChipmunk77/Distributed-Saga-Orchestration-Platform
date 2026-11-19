from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from src.tenants.controller import current_tenant
from src.tenants.models import TenantModel
from src.utils.db import get_db
from src.webhooks import controller
from src.webhooks.dtos import (deliveryResponse, endpointResponse, endpointSchema,
    newEndpointResponse)

webhookRouter = APIRouter(prefix="/v1")

DB = Annotated[Session, Depends(get_db)]
Tenant = Annotated[TenantModel, Depends(current_tenant)]

@webhookRouter.post("/webhook-endpoints", response_model=newEndpointResponse,
    status_code=status.HTTP_201_CREATED)
def create_endpoint(body: endpointSchema, tenant: Tenant, db: DB):
    return controller.create_endpoint(body, tenant, db)

@webhookRouter.get("/webhook-endpoints", response_model=list[endpointResponse])
def list_endpoints(tenant: Tenant, db: DB):
    return controller.list_endpoints(tenant, db)

@webhookRouter.delete("/webhook-endpoints/{endpoint_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_endpoint(endpoint_id: UUID, tenant: Tenant, db: DB):
    controller.delete_endpoint(endpoint_id, tenant, db)

@webhookRouter.get("/webhook-deliveries", response_model=list[deliveryResponse])
def list_deliveries(tenant: Tenant, db: DB):
    return controller.list_deliveries(tenant, db)
