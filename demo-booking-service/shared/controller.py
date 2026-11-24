"""The contract every tenant service has to follow: idempotent action and compensation."""
import os
import random
import time
import uuid

from fastapi import HTTPException, status
from sqlalchemy import update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from shared.dtos import chaosSchema, stepRequest
from shared.models import BookingModel, StockModel
from shared.settings import get_settings

chaos = chaosSchema(mode="normal")

def set_chaos(body: chaosSchema):
    chaos.mode = body.mode
    chaos.flaky_percent = body.flaky_percent
    return chaos

def locked_booking(body: stepRequest, db: Session) -> BookingModel:
    """Create the row if it is missing, then lock it. Parallel calls now wait in line."""
    key = f"{body.saga_id}:{body.step}"
    db.execute(insert(BookingModel).values(key=key, saga_id=body.saga_id, status="NEW")
        .on_conflict_do_nothing())
    return db.query(BookingModel).filter(BookingModel.key == key).with_for_update().one()

def result_of(booking: BookingModel) -> dict:
    return {"reference": booking.reference, "status": booking.status}

def apply_action(body: stepRequest, db: Session, uses_stock: bool):
    mode = chaos.mode
    if mode == "fail_clean":
        raise HTTPException(status.HTTP_402_PAYMENT_REQUIRED, "Declined, nothing was recorded")
    if mode == "flaky" and random.randrange(100) < chaos.flaky_percent:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Temporary fault")
    if mode == "slow":
        time.sleep(get_settings().HANG_SECONDS)  # slow BEFORE the work: it can commit very late

    booking = locked_booking(body, db)
    if booking.status == "APPLIED":
        return result_of(booking)  # same key again: same answer, no second effect
    if booking.status == "CANCELLED":
        # the undo already ran. Without this check a late action would leak a reservation
        raise HTTPException(status.HTTP_409_CONFLICT, "Already cancelled")

    if uses_stock:
        # one atomic statement, so two buyers cannot both take the last item
        taken = db.execute(update(StockModel).where(StockModel.id == 1, StockModel.available > 0)
            .values(available=StockModel.available - 1))
        if taken.rowcount != 1:
            db.rollback()
            raise HTTPException(status.HTTP_409_CONFLICT, "Sold out")

    booking.status = "APPLIED"
    booking.reference = f"ref-{uuid.uuid4().hex[:10]}"
    result = result_of(booking)
    db.commit()

    if mode == "commit_then_hang":
        time.sleep(get_settings().HANG_SECONDS)
    if mode == "crash_after_commit":
        os._exit(1)
    return result

def undo_action(body: stepRequest, db: Session, uses_stock: bool):
    if chaos.mode == "fail_undo":
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Undo is broken right now")

    # the action step and its compensation share saga_id and step, so they share the row
    booking = locked_booking(body, db)
    if booking.status == "APPLIED" and uses_stock:
        db.execute(update(StockModel).where(StockModel.id == 1)
            .values(available=StockModel.available + 1))
    # also written when the action never ran: this is the mark that blocks a late one
    booking.status = "CANCELLED"
    result = result_of(booking)
    db.commit()
    return result

def service_state(db: Session, saga_id: str | None, uses_stock: bool):
    query = db.query(BookingModel)
    if saga_id:
        query = query.filter(BookingModel.saga_id == saga_id)
    bookings = [{"saga_id": b.saga_id, "status": b.status, "reference": b.reference}
        for b in query.order_by(BookingModel.key).limit(100)]
    stock = db.get(StockModel, 1).available if uses_stock else None
    return {"bookings": bookings, "available": stock, "chaos": chaos.mode}
