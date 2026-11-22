import pika

from src.utils.settings import settings

def dead_letter_queue() -> str:
    return f"{settings.WEBHOOK_QUEUE}.dlq"

def connect():
    connection = pika.BlockingConnection(pika.URLParameters(settings.RABBITMQ_URL))
    channel = connection.channel()
    channel.queue_declare(queue=settings.WEBHOOK_QUEUE, durable=True)
    channel.queue_declare(queue=dead_letter_queue(), durable=True)
    channel.confirm_delivery()  # publish fails loudly if the broker did not take the message
    return connection, channel

def publish(channel, queue: str, body: str) -> None:
    channel.basic_publish(exchange="", routing_key=queue, body=body.encode(), mandatory=True,
        properties=pika.BasicProperties(delivery_mode=pika.DeliveryMode.Persistent))
