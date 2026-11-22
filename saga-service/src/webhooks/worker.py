"""Webhook delivery: python -m src.webhooks.worker"""
import logging
import random
import time
from datetime import timedelta
from uuid import UUID

from sqlalchemy import func, select

from src.utils import safe_http
from src.utils.db import LocalSession
from src.utils.helper import canonical_json, decrypt, sign
from src.utils.settings import settings
from src.webhooks import queue
from src.webhooks.models import DeliveryModel, EndpointModel, OutboxModel

log = logging.getLogger("harmony.webhooks")

def retry_delay(attempts: int) -> float:
    # exponent is capped so a long outage cannot overflow the float
    delay = min(settings.WEBHOOK_MAX_BACKOFF_SECONDS,
        settings.WEBHOOK_BASE_BACKOFF_SECONDS * 2 ** min(attempts - 1, 20))
    return random.uniform(delay / 2, delay)

def send(endpoint: EndpointModel, event: OutboxModel) -> safe_http.HttpResult:
    body = canonical_json({"id": f"evt_{event.id}", "type": event.type,
        "created_at": event.created_at.isoformat(), "data": event.payload})
    headers = {"Harmony-Signature": sign(decrypt(endpoint.secret_encrypted), body),
        "Harmony-Event-Id": f"evt_{event.id}"}
    try:
        return safe_http.post(endpoint.url, body, headers, timeout=5)
    except safe_http.BlockedURL as exc:
        return safe_http.HttpResult(None, error=f"blocked: {exc}")

def deliver(delivery_id: UUID, channel) -> None:
    with LocalSession() as db:
        # WAIT for the lock, no skip_locked: the message can arrive before the relay committed.
        # A duplicate waits too, then sees the row finished or not due yet, and is dropped
        delivery = db.query(DeliveryModel).filter(DeliveryModel.id == delivery_id,
            DeliveryModel.status == "PENDING", DeliveryModel.next_attempt_at <= func.now(),
        ).with_for_update().first()
        if not delivery:
            return
        endpoint = db.get(EndpointModel, delivery.endpoint_id)
        if not endpoint.active:
            delivery.status = "CANCELLED"
            db.commit()
            return

        result = send(endpoint, db.get(OutboxModel, delivery.event_id))
        delivery.attempts += 1
        delivery.queued_at = None
        if result.status is not None and 200 <= result.status < 300:
            delivery.status = "DELIVERED"
            delivery.last_error = None
        else:
            delivery.last_error = result.error or f"http {result.status}"
            now = db.scalar(select(func.clock_timestamp()))
            if (now - delivery.created_at).total_seconds() >= settings.WEBHOOK_MAX_AGE_SECONDS:
                delivery.status = "FAILED"
                queue.publish(channel, queue.dead_letter_queue(), str(delivery.id))
            else:
                delivery.next_attempt_at = now + timedelta(seconds=retry_delay(delivery.attempts))
        log.info("delivery=%s attempt=%s status=%s", delivery.id, delivery.attempts,
            delivery.status)
        db.commit()

def on_message(channel, method, _properties, body: bytes) -> None:
    try:
        deliver(UUID(body.decode()), channel)
    except ValueError:
        log.error("dropping bad message %r", body[:100])
    except Exception:
        log.exception("delivery failed, message goes back to the queue")
        time.sleep(1)
        channel.basic_nack(method.delivery_tag, requeue=True)
        return
    channel.basic_ack(method.delivery_tag)

def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    logging.getLogger("pika").setLevel(logging.WARNING)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    while True:
        try:
            _, channel = queue.connect()
            channel.basic_qos(prefetch_count=1)
            channel.basic_consume(queue=settings.WEBHOOK_QUEUE, on_message_callback=on_message)
            channel.start_consuming()
        except KeyboardInterrupt:
            return
        except Exception:
            log.exception("lost rabbitmq, reconnecting")
            time.sleep(2)

if __name__ == "__main__":
    main()
