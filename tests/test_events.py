
import events
import json
import sys
from pathlib import Path

SERVICE_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SERVICE_DIR))


class FakeProducer:
    def __init__(self, config=None):
        self.config = config
        self.messages = []
        self.polled = []
        self.flush_calls = []

    def produce(self, **kwargs):
        self.messages.append(kwargs)

    def poll(self, timeout):
        self.polled.append(timeout)

    def flush(self, timeout):
        self.flush_calls.append(timeout)
        return 0


def test_publish_event_builds_correct_envelope(monkeypatch):
    fake = FakeProducer()

    monkeypatch.setattr(events, "_producer", None)
    monkeypatch.setattr(events, "_get_producer", lambda: fake)

    events.publish_event(
        "ShipmentCreated",
        "shipping",
        "order-123",
        {"shipmentId": "shipment-1"},
    )

    assert len(fake.messages) == 1

    message = fake.messages[0]
    payload = json.loads(message["value"])

    assert message["topic"] == events.KAFKA_TOPIC
    assert message["key"] == "order-123"

    assert payload["eventId"]
    assert payload["eventType"] == "ShipmentCreated"
    assert payload["source"] == "shipping"
    assert payload["orderId"] == "order-123"
    assert payload["data"] == {"shipmentId": "shipment-1"}
    assert payload["occurredAt"].endswith("Z")

    assert fake.polled == [0]

    events.close_producer()


def test_kafka_failure_does_not_raise_exception(monkeypatch):
    def failing_producer():
        raise RuntimeError("Kafka is unavailable")

    monkeypatch.setattr(events, "_producer", None)
    monkeypatch.setattr(events, "_get_producer", failing_producer)

    # Kafka failure must not propagate to the caller.
    events.publish_event(
        "ShipmentCreated",
        "shipping",
        "order-456",
        {},
    )

    assert events._producer is None


def test_close_producer_flushes_messages(monkeypatch):
    fake = FakeProducer()

    monkeypatch.setattr(events, "_producer", fake)

    events.close_producer()

    assert fake.flush_calls == [5]
    assert events._producer is None
