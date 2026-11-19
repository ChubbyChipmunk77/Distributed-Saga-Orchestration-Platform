from uuid import UUID

from fastapi import status
from sqlalchemy.orm import Session

from src.tenants.models import TenantModel
from src.utils.errors import ApiError
from src.utils.helper import encrypt, new_signing_secret
from src.webhooks.dtos import endpointSchema
from src.webhooks.models import DeliveryModel, EndpointModel

def create_endpoint(body: endpointSchema, tenant: TenantModel, db: Session):
    secret = new_signing_secret()
    row = EndpointModel(tenant_id=tenant.id, url=str(body.url),
        event_types=sorted(set(body.event_types)), secret_encrypted=encrypt(secret))
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"id": row.id, "url": row.url, "event_types": row.event_types,
        "created_at": row.created_at, "secret": secret}

def list_endpoints(tenant: TenantModel, db: Session):
    return db.query(EndpointModel).filter(EndpointModel.tenant_id == tenant.id,
        EndpointModel.active.is_(True)).order_by(EndpointModel.id).all()

def delete_endpoint(endpoint_id: UUID, tenant: TenantModel, db: Session):
    row = db.query(EndpointModel).filter(EndpointModel.id == endpoint_id,
        EndpointModel.tenant_id == tenant.id, EndpointModel.active.is_(True)).first()
    if not row:
        raise ApiError(status.HTTP_404_NOT_FOUND, "endpoint_not_found",
            "Webhook endpoint not found")
    row.active = False
    db.commit()

def list_deliveries(tenant: TenantModel, db: Session):
    return db.query(DeliveryModel).filter(DeliveryModel.tenant_id == tenant.id).order_by(
        DeliveryModel.id.desc()).limit(50).all()
