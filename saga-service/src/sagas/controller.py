from datetime import datetime, timedelta
from uuid import UUID

from fastapi import status
from sqlalchemy import func, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from src.definitions.controller import get_definition
from src.definitions.models import DefinitionModel
from src.sagas.dtos import Phase, SagaStatus, StepStatus, sagaSchema
from src.sagas.models import AttemptModel, SagaModel, StepModel
from src.tenants.models import TenantModel
from src.utils.errors import ApiError
from src.utils.helper import canonical_json, sha256

def to_response(saga: SagaModel, definition: DefinitionModel) -> dict:
    return {"id": saga.id, "definition": definition.name, "version": definition.version,
        "status": saga.status, "failure_reason": saga.failure_reason,
        "created_at": saga.created_at, "completed_at": saga.completed_at}

def find_saga(saga_id: UUID, tenant: TenantModel, db: Session) -> SagaModel:
    # always filter by tenant_id, another tenant's saga looks exactly like a missing one
    saga = db.query(SagaModel).filter(SagaModel.id == saga_id,
        SagaModel.tenant_id == tenant.id).first()
    if not saga:
        raise ApiError(status.HTTP_404_NOT_FOUND, "saga_not_found", "Saga not found")
    return saga

def existing_saga(idempotency_key: str, request_hash: str, tenant: TenantModel, db: Session):
    saga = db.query(SagaModel).filter(SagaModel.tenant_id == tenant.id,
        SagaModel.idempotency_key == idempotency_key).first()
    if not saga:
        return None
    if saga.request_hash != request_hash:
        raise ApiError(status.HTTP_422_UNPROCESSABLE_CONTENT, "idempotency_key_reuse",
            "This Idempotency-Key was used with a different body")
    return to_response(saga, db.get(DefinitionModel, saga.definition_id))

def start_saga(body: sagaSchema, idempotency_key: str, tenant: TenantModel, db: Session):
    request_hash = sha256(canonical_json(body.model_dump()))
    found = existing_saga(idempotency_key, request_hash, tenant, db)
    if found:
        return found

    definition = get_definition(body.definition, body.version, tenant, db)
    saga = SagaModel(tenant_id=tenant.id, definition_id=definition.id,
        status=SagaStatus.PENDING, payload=body.payload, idempotency_key=idempotency_key,
        request_hash=request_hash,
        deadline_at=func.now() + timedelta(seconds=definition.spec["saga_timeout_s"]))
    db.add(saga)
    try:
        db.flush()
        for position, step in enumerate(definition.spec["steps"]):
            db.add(StepModel(saga_id=saga.id, tenant_id=tenant.id, step_name=step["name"],
                phase=Phase.ACTION, position=position, status=StepStatus.PENDING))
        db.commit()
    except IntegrityError:
        # a parallel request with the same key committed first, return its saga
        db.rollback()
        found = existing_saga(idempotency_key, request_hash, tenant, db)
        if not found:
            raise
        return found

    db.refresh(saga)
    return to_response(saga, definition)

def get_saga(saga_id: UUID, tenant: TenantModel, db: Session):
    saga = find_saga(saga_id, tenant, db)
    steps = db.query(StepModel).filter(StepModel.saga_id == saga.id,
        StepModel.tenant_id == tenant.id).order_by(StepModel.phase, StepModel.position).all()
    definition = db.get(DefinitionModel, saga.definition_id)
    return {**to_response(saga, definition), "steps": steps}

def list_sagas(tenant: TenantModel, db: Session, saga_status: SagaStatus | None,
    created_after: datetime | None, cursor: UUID | None, limit: int):
    query = db.query(SagaModel, DefinitionModel).join(
        DefinitionModel, DefinitionModel.id == SagaModel.definition_id
    ).filter(SagaModel.tenant_id == tenant.id)
    if saga_status:
        query = query.filter(SagaModel.status == saga_status)
    if created_after:
        query = query.filter(SagaModel.created_at > created_after)
    if cursor:
        # UUIDv7 ids are time ordered, so the id itself is the cursor
        query = query.filter(SagaModel.id < cursor)

    rows = query.order_by(SagaModel.id.desc()).limit(limit + 1).all()
    items = [to_response(saga, definition) for saga, definition in rows[:limit]]
    next_cursor = items[-1]["id"] if len(rows) > limit else None
    return {"items": items, "next_cursor": next_cursor}

def get_timeline(saga_id: UUID, tenant: TenantModel, db: Session):
    find_saga(saga_id, tenant, db)
    return db.query(AttemptModel).filter(AttemptModel.saga_id == saga_id,
        AttemptModel.tenant_id == tenant.id).order_by(AttemptModel.id).all()

def retry_saga(saga_id: UUID, tenant: TenantModel, db: Session):
    find_saga(saga_id, tenant, db)
    # conditional update: if two operators click retry together, only one of them changes the row
    result = db.execute(update(SagaModel).where(SagaModel.id == saga_id,
        SagaModel.tenant_id == tenant.id,
        SagaModel.status == SagaStatus.COMPENSATION_FAILED,
    ).values(status=SagaStatus.COMPENSATING, next_run_at=func.now(), completed_at=None))
    if result.rowcount != 1:
        raise ApiError(status.HTTP_409_CONFLICT, "not_retryable",
            "Only a saga in COMPENSATION_FAILED can be retried")

    db.query(StepModel).filter(StepModel.saga_id == saga_id,
        StepModel.phase == Phase.COMPENSATION, StepModel.status == StepStatus.FAILED,
    ).update({"status": StepStatus.PENDING, "attempts": 0})
    db.commit()
    return get_saga(saga_id, tenant, db)
