"""Engine process. Start as many as you want: python -m src.engine.worker"""
import logging
import os
import signal
import socket
import time
from datetime import timedelta

from sqlalchemy import func, or_

from src.engine import executor, state
from src.sagas.dtos import ACTIVE
from src.sagas.models import SagaModel
from src.utils.db import LocalSession
from src.utils.settings import settings

log = logging.getLogger("harmony.engine")
WORKER_ID = f"{socket.gethostname()}:{os.getpid()}"

def claim_saga(worker_id: str = WORKER_ID):
    """Returns (saga_id, lease_version) or None.

    This one query finds new sagas, due retries and sagas of dead workers,
    so no separate reconciler process is needed.
    """
    with LocalSession() as db:
        saga = db.query(SagaModel).filter(
            SagaModel.status.in_(ACTIVE),
            SagaModel.next_run_at <= func.now(),
            or_(SagaModel.lease_expires_at.is_(None), SagaModel.lease_expires_at < func.now()),
        ).order_by(SagaModel.next_run_at).limit(1).with_for_update(skip_locked=True).first()
        if not saga:
            return None

        if saga.lease_owner:
            log.warning("saga=%s lease of %s expired, taking over", saga.id, saga.lease_owner)
        saga.lease_owner = worker_id
        saga.lease_version += 1
        saga.lease_expires_at = func.now() + timedelta(seconds=settings.LEASE_SECONDS)
        claim = (saga.id, saga.lease_version)
        db.commit()
        return claim

def run_once() -> bool:
    claim = claim_saga()
    if not claim:
        return False
    try:
        executor.run_saga(*claim)
    except state.LeaseLost as exc:
        log.warning("%s", exc)
    return True

def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    running = True

    def stop(*_):
        nonlocal running
        running = False

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    log.info("worker %s started", WORKER_ID)

    while running:
        try:
            if not run_once():
                time.sleep(settings.ENGINE_IDLE_SECONDS)
        except Exception:
            # the lease expires and the saga is picked up again
            log.exception("engine loop error")
            time.sleep(1)

if __name__ == "__main__":
    main()
