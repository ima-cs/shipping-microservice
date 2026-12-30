"""Run with docker exec on the isolated final-image stack; only Orders is simulated."""
import hashlib
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import httpx
import pika
from confluent_kafka import Consumer

from database import get_db


class OrdersStub(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b'{"status":"PAID"}')

    def do_PATCH(self):
        self.send_response(204)
        self.end_headers()

    def log_message(self, *args):
        pass


server = HTTPServer(("127.0.0.1", 8084), OrdersStub)
threading.Thread(target=server.serve_forever, daemon=True).start()
key = "final-" + uuid.uuid4().hex
client = httpx.Client(base_url="http://127.0.0.1:8086", timeout=10)
assert client.get("/health").json() == {"status": "UP"}
assert client.get("/api/shipments").status_code == 200
body = {"orderId": key, "address": {"name": "Test", "address": "1 Rue", "city": "Rabat"}}
created = client.post("/api/shipments", json=body)
assert created.status_code == 201, created.text
assert client.post("/api/shipments", json=body).json()["id"] == created.json()["id"]
assert client.post("/api/shipments", json=body).status_code == 200
assert client.get("/api/shipments/order/" + key).status_code == 200
assert client.patch("/api/shipments/" + created.json()["id"] + "/status", json={"status": "DELIVERED"}).status_code == 409
print("PASS real HTTP health/list/create/lookup/idempotence/invalid transition; Orders stub", flush=True)

command = {"type": "ShipmentCancelRequested", "messageId": str(uuid.uuid4()), "orderId": key}
with pika.BlockingConnection(pika.URLParameters(os.environ["RABBITMQ_URL"])) as connection:
    channel = connection.channel()
    channel.queue_declare(queue="shipping_requests", durable=True)
    for attempt in range(2):
        channel.basic_publish(exchange="", routing_key="shipping_requests", body=json.dumps(command), properties=pika.BasicProperties(delivery_mode=2))
deadline = time.monotonic() + 40
while time.monotonic() < deadline:
    with get_db().connection as connection:
        status = connection.execute("SELECT status FROM shipments WHERE order_id=%s", (key,)).fetchone()["status"]
        inbox = connection.execute("SELECT count(*) AS n FROM saga_inbox WHERE message_id=%s", (command["messageId"],)).fetchone()["n"]
    if status == "CANCELLED" and inbox == 1:
        break
    time.sleep(0.5)
assert status == "CANCELLED" and inbox == 1
print("PASS real RabbitMQ compensation command and PostgreSQL inbox deduplication", flush=True)

consumer = Consumer({"bootstrap.servers": os.environ["KAFKA_BOOTSTRAP_SERVERS"], "group.id": key, "auto.offset.reset": "earliest"})
consumer.subscribe(["ecommerce-events"])
received = set()
deadline = time.monotonic() + 60
while time.monotonic() < deadline:
    message = consumer.poll(1)
    if message is None or message.error():
        continue
    event = json.loads(message.value())
    if event.get("orderId") == key:
        received.add(event["eventType"])
    if {"ShipmentCreated", "ShipmentCancelled", "ShipmentStatusChanged"} <= received:
        break
consumer.close()
assert {"ShipmentCreated", "ShipmentCancelled", "ShipmentStatusChanged"} <= received, received
print("PASS real Kafka consumption of committed outbox events", flush=True)

with tempfile.TemporaryDirectory() as folder:
    source = Path(folder) / "source.db"
    with sqlite3.connect(source) as connection:
        connection.executescript(Path("db/schema.sql").read_text())
        connection.executescript(Path("db/seed.sql").read_text())
    before = hashlib.sha256(source.read_bytes()).hexdigest()
    for attempt in range(2):
        subprocess.run([sys.executable, "migrate_sqlite.py", str(source)], check=True)
    assert hashlib.sha256(source.read_bytes()).hexdigest() == before
print("PASS real SQLite to PostgreSQL migration, retry and unchanged source", flush=True)
print("PERSISTENCE_ORDER=" + key, flush=True)
server.shutdown()
