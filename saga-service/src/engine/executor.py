"""Runs a claimed saga: commit IN_FLIGHT, call the tenant, commit the result."""
import logging
import time
from dataclasses import dataclass
from datetime import timedelta
from enum import Enum

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from src.definitions.models import DefinitionModel
from src.engine import state
from src.sagas.dtos import ACTIVE, Phase, SagaStatus, StepStatus
from src.sagas.models import AttemptModel, SagaModel, StepModel
from src.tenants.models import TenantModel
from src.utils import safe_http
from src.utils.db import LocalSession
from src.utils.helper import backoff_seconds, canonical_json, decrypt, sign
from src.utils.settings import settings

log = logging.getLogger("harmony.engine")

class Outcome(Enum):
    SUCCESS = "success"
    DEFINITIVE = "definitive"  # the tenant said a clear "no"
    RETRYABLE = "retryable"  # temporary, or we do not know what happened

@dataclass
class Call:
    step_name: str
    phase: str
    attempt: int
    url: str
    method: str
    timeout: float
    retry: dict
    body: bytes
    headers: dict

def classify(status: int | None, phase: str) -> Outcome:
    if status is not None and 200 <= status < 300:
        return Outcome.SUCCESS
    # a compensation must not give up on the first 4xx, it is retried until attempts run out
    if phase == Phase.ACTION and status is not None and 400 <= status < 500 \
        and status not in (408, 429):
        return Outcome.DEFINITIVE
    return Outcome.RETRYABLE

def lease_for(timeout: float) -> float:
    # the lease must outlive the slowest allowed call
    return max(settings.LEASE_SECONDS, timeout + 10)

def load(db: Session, saga_id):
    saga = db.get(SagaModel, saga_id)
    definition = db.get(DefinitionModel, saga.definition_id)
    steps = db.query(StepModel).filter(StepModel.saga_id == saga_id).all()
    return saga, definition, steps

def build_call(db: Session, saga: SagaModel, definition: DefinitionModel,
    steps: list[StepModel], step: StepModel) -> Call:
    spec = next(s for s in definition.spec["steps"] if s["name"] == step.step_name)
    http = spec[step.phase]
    actions = {s.step_name: s for s in steps if s.phase == Phase.ACTION}

    body = {"saga_id": str(saga.id), "step": step.step_name, "payload": saga.payload}
    if step.phase == Phase.ACTION:
        body["previous_results"] = {name: s.response for name, s in actions.items()
            if s.status == StepStatus.SUCCEEDED}
    else:
        # null for an in doubt step, we never got its response
        body["action_response"] = actions[step.step_name].response
    raw = canonical_json(body)

    secret = decrypt(db.get(TenantModel, saga.tenant_id).signing_secret_encrypted)
    headers = {
        # same key on every retry, this is what makes retries safe
        "Idempotency-Key": f"{saga.id}:{step.step_name}:{step.phase}",
        "Harmony-Saga-Id": str(saga.id),
        "Harmony-Step": step.step_name,
        "Harmony-Phase": step.phase,
        "Harmony-Attempt": str(step.attempts),
        "Harmony-Signature": sign(secret, raw),
    }
    return Call(step.step_name, step.phase, step.attempts, http["url"], http["method"],
        http["timeout_ms"] / 1000, http["retry"], raw, headers)

def prepare(saga_id, lease_version: int) -> Call | bool:
    """Transaction 1. Returns the call to make, or False/True: stop / look again."""
    with LocalSession() as db:
        state.fence(db, saga_id, lease_version, settings.LEASE_SECONDS)
        saga, definition, steps = load(db, saga_id)
        if saga.status not in ACTIVE:
            state.release_lease(saga)
            db.commit()
            return False
        if saga.status == SagaStatus.PENDING:
            saga.status = SagaStatus.RUNNING

        step = state.next_step(saga, steps)
        if step is None:
            final = SagaStatus.COMPENSATED if saga.status == SagaStatus.COMPENSATING \
                else SagaStatus.COMPLETED
            state.finish(db, saga, definition, final)
            db.commit()
            log.info("saga=%s tenant=%s finished %s", saga_id, saga.tenant_id, final)
            return False

        if saga.status == SagaStatus.RUNNING and db.scalar(select(func.now())) >= saga.deadline_at:
            state.start_compensation(db, saga, definition, steps, "saga timeout")
            db.commit()
            return True

        if step.status == StepStatus.IN_FLIGHT:
            # a retry, or a worker died mid call. Either way the tenant may have done the work
            step.in_doubt = True
        step.status = StepStatus.IN_FLIGHT
        step.attempts += 1
        step.started_at = func.now()
        call = build_call(db, saga, definition, steps, step)
        state.fence(db, saga_id, lease_version, lease_for(call.timeout))
        db.commit()  # IN_FLIGHT is durable BEFORE the network call
        return call

def send(call: Call) -> tuple[Outcome, safe_http.HttpResult]:
    try:
        result = safe_http.post(call.url, call.body, call.headers, call.timeout, call.method)
    except safe_http.BlockedURL as exc:
        outcome = Outcome.DEFINITIVE if call.phase == Phase.ACTION else Outcome.RETRYABLE
        return outcome, safe_http.HttpResult(None, error=f"blocked: {exc}")
    return classify(result.status, call.phase), result

def record(saga_id, lease_version: int, call: Call, outcome: Outcome,
    result: safe_http.HttpResult, duration_ms: int) -> bool:
    """Transaction 2. Returns True if this worker should continue with the saga."""
    with LocalSession() as db:
        state.fence(db, saga_id, lease_version, settings.LEASE_SECONDS)
        saga, definition, steps = load(db, saga_id)
        step = next(s for s in steps if s.step_name == call.step_name and s.phase == call.phase)

        error = result.error
        if not error and outcome != Outcome.SUCCESS:
            error = f"http {result.status}"
        db.add(AttemptModel(tenant_id=saga.tenant_id, saga_id=saga.id, step_name=call.step_name,
            phase=call.phase, attempt_no=call.attempt, http_status=result.status, error=error,
            duration_ms=duration_ms))
        step.last_http_status = result.status
        step.last_error = error
        keep_going = True

        if outcome == Outcome.SUCCESS:
            step.status = StepStatus.SUCCEEDED
            step.in_doubt = False
            step.response = result.body
            step.finished_at = func.now()

        elif outcome == Outcome.RETRYABLE and step.attempts < call.retry["max_attempts"]:
            step.in_doubt = True
            delay = backoff_seconds(step.attempts, call.retry["initial_backoff_ms"] / 1000,
                call.retry["backoff_multiplier"], call.retry["max_backoff_ms"] / 1000,
                call.retry["jitter"])
            # store the retry time and let go, no worker sleeps while it waits
            next_run = func.now() + timedelta(seconds=delay)
            if saga.status == SagaStatus.RUNNING:
                next_run = func.least(next_run, saga.deadline_at)
            saga.next_run_at = next_run
            state.release_lease(saga)
            keep_going = False

        else:
            step.status = StepStatus.FAILED
            step.finished_at = func.now()
            if outcome == Outcome.RETRYABLE:
                step.in_doubt = True
            if step.phase == Phase.ACTION:
                state.start_compensation(db, saga, definition, steps,
                    f"step {step.step_name} failed: {error}")
            else:
                saga.failure_reason = f"compensation of {step.step_name} failed: {error}"
                state.finish(db, saga, definition, SagaStatus.COMPENSATION_FAILED)
                keep_going = False

        db.commit()
        log.info("saga=%s step=%s phase=%s attempt=%s outcome=%s status=%s", saga_id,
            call.step_name, call.phase, call.attempt, outcome.value, result.status)
        return keep_going

def run_saga(saga_id, lease_version: int) -> None:
    while True:
        call = prepare(saga_id, lease_version)
        if call is False:
            return
        if call is True:
            continue
        started = time.monotonic()
        outcome, result = send(call)  # no database transaction is open here
        duration_ms = int((time.monotonic() - started) * 1000)
        if not record(saga_id, lease_version, call, outcome, result, duration_ms):
            return
