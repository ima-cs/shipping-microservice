
import sqlite3
import sys
from pathlib import Path

from fastapi.testclient import TestClient

SERVICE_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SERVICE_DIR))

import events
import main
import shipping_service


class NoopConsumer:
    """Prevent a real RabbitMQ consumer from starting during tests."""

    def start(self):
        pass

    def stop(self):
        pass


def test_create_shipment_succeeds_when_kafka_is_down(
    tmp_path, monkeypatch
):
    # 1. Use an isolated temporary SQLite database.
    db_path = tmp_path / "shipping_test.db"

    connection = sqlite3.connect(db_path)
    connection.execute("""
        CREATE TABLE shipments (
            id TEXT PRIMARY KEY,
            order_id TEXT NOT NULL UNIQUE,
            recipient_name TEXT NOT NULL,
            address TEXT NOT NULL,
            city TEXT NOT NULL,
            tracking_number TEXT NOT NULL,
            status TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
    """)
    connection.commit()
    connection.close()

    def temporary_get_db():
        conn = sqlite3.connect(db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    monkeypatch.setattr(
        shipping_service,
        "get_db",
        temporary_get_db
    )

    # 2. Simulate an existing PAID order.
    async def fake_fetch_order(order_id):
        return {"id": order_id, "status": "PAID"}, None

    monkeypatch.setattr(
        shipping_service,
        "_fetch_order",
        fake_fetch_order
    )

    # 3. Simulate Kafka being unavailable.
    def failing_producer():
        raise RuntimeError("Kafka is unavailable")

    monkeypatch.setattr(events, "_producer", None)
    monkeypatch.setattr(
        events,
        "_get_producer",
        failing_producer
    )

    # 4. Prevent a real consumer from starting.
    monkeypatch.setattr(
        main,
        "ShippingConsumer",
        NoopConsumer,
        raising=False
    )

    # 5. Send the HTTP request.
    payload = {
        "orderId": "order-kafka-test",
        "address": {
            "name": "Test User",
            "address": "Test Street",
            "city": "Casablanca",
        },
    }

    with TestClient(main.app) as client:
        response = client.post(
            "/api/shipments",
            json=payload
        )

    # 6. HTTP creation must succeed despite Kafka failure.
    assert response.status_code == 201

    body = response.json()
    assert body["orderId"] == "order-kafka-test"
    assert body["status"] == "PREPARING"

    # 7. Verify that the shipment was saved in SQLite.
    conn = temporary_get_db()

    try:
        row = conn.execute(
            "SELECT * FROM shipments WHERE order_id = ?",
            ("order-kafka-test",)
        ).fetchone()

        assert row is not None
        assert row["status"] == "PREPARING"

    finally:
        conn.close()

    assert events._producer is None
