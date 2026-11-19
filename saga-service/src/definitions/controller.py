from fastapi import status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from src.definitions.dtos import definitionSchema
from src.definitions.models import DefinitionModel
from src.tenants.models import TenantModel
from src.utils.errors import ApiError

def create_definition(body: definitionSchema, tenant: TenantModel, db: Session):
    row = DefinitionModel(tenant_id=tenant.id, name=body.name, version=body.version,
        spec=body.model_dump(mode="json"))
    db.add(row)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise ApiError(status.HTTP_409_CONFLICT, "definition_exists",
            "This name and version already exist. Register a new version")
    db.refresh(row)
    return row

def list_definitions(tenant: TenantModel, db: Session):
    return db.query(DefinitionModel).filter(DefinitionModel.tenant_id == tenant.id).order_by(
        DefinitionModel.name, DefinitionModel.version.desc()).all()

def get_definition(name: str, version: int, tenant: TenantModel, db: Session):
    row = db.query(DefinitionModel).filter(DefinitionModel.tenant_id == tenant.id,
        DefinitionModel.name == name, DefinitionModel.version == version).first()
    if not row:
        raise ApiError(status.HTTP_404_NOT_FOUND, "definition_not_found", "Definition not found")
    return row
