"""The tenant's own backend: confirms bookings and receives Harmony webhooks."""
from fastapi import Depends
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from dtos import eventSchema
from models import EventModel
from shared.router import create_service
from shared.security import signed_webhook

# EventModel is imported above, so create_service also creates its table
app, get_db = create_service("Merchant", "merchant_db", prefix="/booking", action="confirm")

@app.post("/webhooks/harmony", dependencies=[Depends(signed_webhook)])
def receive_event(body: eventSchema, db: Session = Depends(get_db)):
    result = db.execute(insert(EventModel).values(event_id=body.id, type=body.type,
        data=body.data).on_conflict_do_nothing())
    db.commit()
    return {"status": "stored" if result.rowcount else "duplicate"}

@app.get("/events")
def list_events(saga_id: str | None = None, db: Session = Depends(get_db)):
    query = db.query(EventModel)
    if saga_id:
        query = query.filter(EventModel.data["saga_id"].astext == saga_id)
    return [{"id": e.event_id, "type": e.type, "data": e.data}
        for e in query.order_by(EventModel.received_at.desc()).limit(100)]
