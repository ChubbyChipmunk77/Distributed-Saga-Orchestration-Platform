"""The late action race, tested on a real service database."""
import uuid

from fastapi import HTTPException
from sqlalchemy.orm import Session

from shared import controller
from shared.db import Base, make_get_db
from shared.dtos import stepRequest
from shared.security import check_signature

engine, _ = make_get_db("flight_db")
Base.metadata.create_all(engine)

def test_action_is_idempotent_and_blocked_after_undo():
    body = stepRequest(saga_id=uuid.uuid4().hex, step="reserve_flight")
    with Session(engine) as db:
        first = controller.apply_action(body, db, uses_stock=False)
        db.commit()
        assert controller.apply_action(body, db, uses_stock=False) == first

    late = stepRequest(saga_id=uuid.uuid4().hex, step="reserve_flight")
    with Session(engine) as db:
        controller.undo_action(late, db, uses_stock=False)  # undo arrives first
        try:
            controller.apply_action(late, db, uses_stock=False)
            raise AssertionError("a late action must be refused")
        except HTTPException as exc:
            assert exc.status_code == 409

def test_bad_signatures_are_refused():
    assert not check_signature("secret", "", b"{}")
    assert not check_signature("secret", "t=1,v1=abc", b"{}")
