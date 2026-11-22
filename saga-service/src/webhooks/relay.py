"""Outbox relay: python -m src.webhooks.relay"""
import logging
import time
from datetime import timedelta

from sqlalchemy import func, or_

from src.utils.db import LocalSession
from src.utils.settings import settings
from src.webhooks import queue
from src.webhooks.models import DeliveryModel, EndpointModel, OutboxModel

log = logging.getLogger("harmony.relay")

def fan_out() -> int:
    """One delivery row per (event, subscribed endpoint)."""
    with LocalSession() as db:
        events = db.query(OutboxModel).filter(OutboxModel.published_at.is_(None)).order_by(
            OutboxModel.created_at).limit(100).with_for_update(skip_locked=True).all()
        for event in events:
            endpoints = db.query(EndpointModel).filter(
                EndpointModel.tenant_id == event.tenant_id, EndpointModel.active.is_(True),
                EndpointModel.event_types.contains([event.type])).all()
            for endpoint in endpoints:
                db.add(DeliveryModel(tenant_id=event.tenant_id, endpoint_id=endpoint.id,
                    event_id=event.id))
            event.published_at = func.now()
        db.commit()
        return len(events)

def publish_due(channel) -> int:
    """Send ids of due deliveries to rabbitmq. First tries and retries both come through here."""
    stale = func.now() - timedelta(seconds=settings.WEBHOOK_REQUEUE_SECONDS)
    with LocalSession() as db:
        deliveries = db.query(DeliveryModel).filter(DeliveryModel.status == "PENDING",
            DeliveryModel.next_attempt_at <= func.now(),
            # queued long ago and still pending: the message was probably lost
            or_(DeliveryModel.queued_at.is_(None), DeliveryModel.queued_at < stale),
        ).order_by(DeliveryModel.next_attempt_at).limit(100).with_for_update(skip_locked=True).all()
        for delivery in deliveries:
            queue.publish(channel, settings.WEBHOOK_QUEUE, str(delivery.id))
            delivery.queued_at = func.now()
        # crash before this commit means the message is sent again. at least once, never zero
        db.commit()
        return len(deliveries)

def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    logging.getLogger("pika").setLevel(logging.WARNING)
    connection = channel = None
    while True:
        try:
            events = fan_out()
            if connection is None or connection.is_closed:
                connection, channel = queue.connect()
            sent = publish_due(channel)
            if not events and not sent:
                connection.sleep(0.5)  # also keeps the rabbitmq heartbeat alive
        except KeyboardInterrupt:
            return
        except Exception:
            log.exception("relay error, retrying")
            connection = None
            time.sleep(2)

if __name__ == "__main__":
    main()
