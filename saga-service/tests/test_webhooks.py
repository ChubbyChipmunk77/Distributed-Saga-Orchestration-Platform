"""Outbox, relay and delivery against a real RabbitMQ."""
import threading
import time
from uuid import UUID

import pytest
from pika.exceptions import AMQPConnectionError
from sqlalchemy import text

from src.utils.db import LocalSession, engine
from src.utils.helper import sign
from src.utils.settings import settings
from src.webhooks import queue, relay, worker
from src.webhooks.models import DeliveryModel
from tests.conftest import drain, start

@pytest.fixture
def channel():
    connection, channel = queue.connect()
    channel.queue_purge(settings.WEBHOOK_QUEUE)
    channel.queue_purge(queue.dead_letter_queue())
    yield channel
    connection.close()

def finished_saga(client, tenant, services):
    endpoint = client.post("/v1/webhook-endpoints", headers=tenant["headers"],
        json={"url": "http://merchant.test/hook"}).json()
    saga_id = start(client, tenant)
    drain()
    return endpoint, saga_id

def take(channel, name: str):
    method, _, body = channel.basic_get(name, auto_ack=True)
    return UUID(body.decode()) if method else None

def delivery() -> DeliveryModel:
    with LocalSession() as db:
        return db.query(DeliveryModel).one()

def test_signed_delivery_and_duplicate_message(client, tenant, services, channel):
    endpoint, saga_id = finished_saga(client, tenant, services)
    assert relay.fan_out() == 1
    assert relay.fan_out() == 0
    assert relay.publish_due(channel) == 1
    assert relay.publish_due(channel) == 0  # already queued

    delivery_id = take(channel, settings.WEBHOOK_QUEUE)
    worker.deliver(delivery_id, channel)
    worker.deliver(delivery_id, channel)  # the same message again

    hooks = [call for call in services.calls if call[0] == "/hook"]
    assert len(hooks) == 1
    _, headers, body = hooks[0]
    timestamp = int(headers["Harmony-Signature"].split(",")[0][2:])
    assert headers["Harmony-Signature"] == sign(endpoint["secret"], body, timestamp)
    assert saga_id.encode() in body
    assert delivery().status == "DELIVERED"

def test_f8_endpoint_down_then_dead_letter(client, tenant, services, channel):
    services.script["/hook"] = [503]
    _, saga_id = finished_saga(client, tenant, services)
    relay.fan_out()
    relay.publish_due(channel)
    worker.deliver(take(channel, settings.WEBHOOK_QUEUE), channel)
    assert (delivery().status, delivery().attempts) == ("PENDING", 1)
    assert delivery().next_attempt_at > delivery().created_at

    with engine.begin() as connection:  # pretend 24 hours passed
        connection.execute(text("UPDATE webhook_deliveries SET next_attempt_at = now(), "
            "created_at = now() - interval '25 hours'"))
    relay.publish_due(channel)
    worker.deliver(take(channel, settings.WEBHOOK_QUEUE), channel)
    assert delivery().status == "FAILED"
    assert take(channel, queue.dead_letter_queue()) == delivery().id

    saga = client.get(f"/v1/sagas/{saga_id}", headers=tenant["headers"]).json()
    assert saga["status"] == "COMPLETED"  # webhook trouble never changes the saga

def test_lost_message_is_published_again(client, tenant, services, channel):
    finished_saga(client, tenant, services)
    relay.fan_out()
    relay.publish_due(channel)
    channel.queue_purge(settings.WEBHOOK_QUEUE)  # the broker lost it
    with engine.begin() as connection:
        connection.execute(text(
            "UPDATE webhook_deliveries SET queued_at = now() - interval '1 hour'"))
    assert relay.publish_due(channel) == 1

def test_message_that_beats_the_relay_commit_is_not_lost(client, tenant, services, channel):
    finished_saga(client, tenant, services)
    relay.fan_out()
    with LocalSession() as relay_db:
        row = relay_db.query(DeliveryModel).with_for_update().one()  # relay still holds it
        consumer = threading.Thread(target=worker.deliver, args=(row.id, channel))
        consumer.start()
        time.sleep(0.3)
        relay_db.commit()
    consumer.join(5)
    assert delivery().status == "DELIVERED"

def test_f9_broker_down_does_not_stop_sagas(client, tenant, services, monkeypatch):
    monkeypatch.setattr(settings, "RABBITMQ_URL", "amqp://guest:guest@127.0.0.1:1/")
    _, saga_id = finished_saga(client, tenant, services)
    relay.fan_out()  # the event waits safely in postgres
    with pytest.raises(AMQPConnectionError):
        queue.connect()
    saga = client.get(f"/v1/sagas/{saga_id}", headers=tenant["headers"]).json()
    assert saga["status"] == "COMPLETED"
    assert delivery().status == "PENDING"
