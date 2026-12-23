"""Shipping compensation command; other services must agree this proposed contract."""
import json, uuid
from datetime import datetime, timezone
from database import get_db

def compensate(command):
    message_id=str(uuid.UUID(command["messageId"]))
    order_id=command["orderId"]
    if not isinstance(order_id,str) or not order_id.strip(): raise ValueError("orderId required")
    if command.get("type") != "ShipmentCancelRequested": raise ValueError("invalid command")
    correlation=command.get("correlationId") or order_id
    db=get_db()
    try:
        inserted=db.execute("INSERT INTO saga_inbox(message_id) VALUES (?) ON CONFLICT DO NOTHING",(message_id,)).rowcount
        if not inserted: db.commit(); return "duplicate"
        row=db.execute("SELECT * FROM shipments WHERE order_id = ? FOR UPDATE",(order_id,)).fetchone()
        if row and row["status"] == "PREPARING":
            now=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            db.execute("UPDATE shipments SET status='CANCELLED',updated_at=? WHERE order_id=?",(now,order_id))
            outcome="ShipmentCancelled"
        elif row and row["status"] == "CANCELLED": outcome="ShipmentCancelled"
        else: outcome="ShipmentCancellationRejected"
        event={"eventId":str(uuid.uuid4()),"eventType":outcome,"source":"shipping", "orderId":order_id,"correlationId":correlation,"causationId":message_id,"occurredAt":datetime.now(timezone.utc).isoformat(),"data":{"shipmentId":row["id"] if row else None,"reason":None if outcome=="ShipmentCancelled" else "missing or already dispatched"}}
        db.execute("INSERT INTO outbox(event_id,order_id,payload) VALUES (?,?,?)",(event["eventId"],order_id,json.dumps(event)))
        if row and outcome=="ShipmentCancelled" and row["status"]=="PREPARING":
            from outbox import enqueue
            snapshot={"id":row["id"],"orderId":order_id,"address":{"city":row["city"]},"trackingNumber":row["tracking_number"],"status":"CANCELLED"}
            enqueue(db,"ShipmentStatusChanged",snapshot,"PREPARING")
        db.commit(); return outcome
    except Exception: db.rollback(); raise
    finally: db.close()
