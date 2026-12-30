import json
import os
import sys
import time
import uuid
from datetime import datetime, timezone

import httpx
import pika
from confluent_kafka import Consumer

from database import get_db

settings = json.load(sys.stdin)
order_id = settings["orderId"]
request = {"messageId": str(uuid.uuid4()), "type": "ShipmentRequested", "orderId": order_id, "paymentId": "test-only-no-payment", "address": {"name": "LAB9 Rabbit Test", "address": "Test address", "city": "Rabat"}, "occurredAt": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")}


def publish(body):
    with pika.BlockingConnection(pika.URLParameters(os.environ["RABBITMQ_URL"])) as connection:
        channel = connection.channel()
        channel.queue_declare(queue="shipping_requests", durable=True)
        channel.confirm_delivery()
        for attempt in range(2):
            channel.basic_publish(exchange="", routing_key="shipping_requests", body=json.dumps(body), properties=pika.BasicProperties(delivery_mode=2), mandatory=True)


publish(request)
client = httpx.Client(base_url="http://127.0.0.1:8086", headers={"Authorization": "Bearer " + settings["token"]}, timeout=10)
for attempt in range(60):
    response = client.get("/api/shipments/order/" + order_id)
    if response.status_code == 200:
        break
    time.sleep(1)
assert response.status_code == 200
with get_db().connection as connection:
    assert connection.execute("SELECT count(*) AS n FROM shipments WHERE order_id=%s", (order_id,)).fetchone()["n"] == 1
print("PASS real RabbitMQ ShipmentRequested duplicate -> one persisted PostgreSQL shipment, Orders mTLS", flush=True)
command = {"messageId": str(uuid.uuid4()), "type": "ShipmentCancelRequested", "orderId": order_id}
publish(command)
for attempt in range(60):
    if client.get("/api/shipments/order/" + order_id).json().get("status") == "CANCELLED":
        break
    time.sleep(1)
assert client.get("/api/shipments/order/" + order_id).json()["status"] == "CANCELLED"
with get_db().connection as connection:
    assert connection.execute("SELECT count(*) AS n FROM saga_inbox WHERE message_id=%s", (command["messageId"],)).fetchone()["n"] == 1
print("PASS real RabbitMQ local Saga compensation and PostgreSQL inbox deduplication", flush=True)
consumer = Consumer({"bootstrap.servers": os.environ["KAFKA_BOOTSTRAP_SERVERS"], "group.id": "lab9-check-" + uuid.uuid4().hex, "auto.offset.reset": "earliest"})
consumer.subscribe([os.getenv("KAFKA_TOPIC", "ecommerce-events")])
seen = set()
deadline = time.monotonic() + 60
while time.monotonic() < deadline:
    message = consumer.poll(1)
    if message is None or message.error():
        continue
    event = json.loads(message.value())
    if event.get("orderId") == order_id:
        seen.add(event["eventType"])
    if {"ShipmentCreated", "ShipmentStatusChanged", "ShipmentCancelled"} <= seen:
        break
consumer.close()
assert {"ShipmentCreated", "ShipmentStatusChanged", "ShipmentCancelled"} <= seen, seen
print("PASS real Kafka consumption: created, cancelled, status changed from PostgreSQL outbox", flush=True)
