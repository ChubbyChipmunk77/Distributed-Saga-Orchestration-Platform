"""State changes of one saga. Nothing here commits, the caller owns the transaction."""
from datetime import timedelta

from sqlalchemy import func, update
from sqlalchemy.orm import Session

from src.definitions.models import DefinitionModel
from src.sagas.dtos import Phase, SagaStatus, StepStatus
from src.sagas.models import SagaModel, StepModel
from src.webhooks.models import OutboxModel

class LeaseLost(Exception):
    pass

def fence(db: Session, saga_id, lease_version: int, lease_seconds: float) -> None:
    """First statement of every engine write.

    It only matches if nobody claimed the saga after us. It also locks the row, so
    nobody can claim it until we commit. And it renews the lease.
    """
    result = db.execute(update(SagaModel).where(SagaModel.id == saga_id,
        SagaModel.lease_version == lease_version,
    ).values(lease_expires_at=func.now() + timedelta(seconds=lease_seconds)))
    if result.rowcount != 1:
        db.rollback()
        raise LeaseLost(f"saga {saga_id} now belongs to another worker")

def release_lease(saga: SagaModel) -> None:
    saga.lease_owner = None
    saga.lease_expires_at = None

def finish(db: Session, saga: SagaModel, definition: DefinitionModel, status: SagaStatus) -> None:
    saga.status = status
    saga.completed_at = func.now()
    release_lease(saga)
    # transactional outbox: the event commits together with the state, or not at all
    db.add(OutboxModel(tenant_id=saga.tenant_id, type=f"saga.{status.lower()}",
        payload={"saga_id": str(saga.id), "status": status, "definition": definition.name}))

def start_compensation(db: Session, saga: SagaModel, definition: DefinitionModel,
    steps: list[StepModel], reason: str) -> None:
    saga.status = SagaStatus.COMPENSATING
    saga.failure_reason = reason
    saga.next_run_at = func.now()
    specs = {spec["name"]: spec for spec in definition.spec["steps"]}

    for step in steps:
        if step.phase != Phase.ACTION:
            continue
        if step.status == StepStatus.IN_FLIGHT:
            # we stopped while the outcome was unknown
            step.status = StepStatus.FAILED
            step.in_doubt = True
            step.finished_at = func.now()

        # undo what succeeded, and also what MIGHT have succeeded
        maybe_done = step.status == StepStatus.FAILED and step.in_doubt
        if step.status == StepStatus.SUCCEEDED or maybe_done:
            has_undo = specs[step.step_name]["compensation"] is not None
            db.add(StepModel(saga_id=saga.id, tenant_id=saga.tenant_id,
                step_name=step.step_name, phase=Phase.COMPENSATION, position=step.position,
                status=StepStatus.PENDING if has_undo else StepStatus.SKIPPED))

def next_step(saga: SagaModel, steps: list[StepModel]) -> StepModel | None:
    compensating = saga.status == SagaStatus.COMPENSATING
    phase = Phase.COMPENSATION if compensating else Phase.ACTION
    open_steps = [step for step in steps if step.phase == phase
        and step.status not in (StepStatus.SUCCEEDED, StepStatus.SKIPPED)]
    if not open_steps:
        return None
    pick = max if compensating else min  # compensations run in reverse order
    return pick(open_steps, key=lambda step: step.position)
