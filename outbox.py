"""Transactional outbox: event row and shipment commit together."""
import json, uuid
from datetime import datetime, timezone

def enqueue(conn, event_type, shipment, previous):
    event = {"eventId": str(uuid.uuid4()), "eventType": event_type, "source": "shipping",
             "occurredAt": datetime.now(timezone.utc).isoformat(), "orderId": shipment["orderId"],
             "data": {"shipmentId": shipment["id"], "trackingNumber": shipment["trackingNumber"],
                      "city": shipment["address"]["city"], "status": shipment["status"], "from": previous}}
    conn.execute("INSERT INTO outbox(event_id, order_id, payload) VALUES (?,?,?)", (event["eventId"], event["orderId"], json.dumps(event)))
