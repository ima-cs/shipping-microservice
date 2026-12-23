"""Integration test: run in Shipping container with dedicated LAB 8 infrastructure."""
import asyncio, json, os, sqlite3, tempfile, uuid
from pathlib import Path
from unittest.mock import AsyncMock, patch
from database import get_db, initialize_database
import shipping_service as s
from saga import compensate
from outbox_worker import relay_one
from confluent_kafka import Producer

initialize_database()
key="lab8-"+uuid.uuid4().hex[:10]
address={"name":"Test", "address":"1 Rue Test", "city":"Rabat"}
async def exercise():
    with patch.object(s,"_fetch_order",new=AsyncMock(return_value=({"status":"PAID"},None))), patch.object(s,"_set_order_status",new=AsyncMock(return_value=None)):
        a,b=await asyncio.gather(s.create_shipment(key,address),s.create_shipment(key,address))
        assert a[0]["id"]==b[0]["id"] and sorted([a[2],b[2]])==[False,True]
        assert (await s.update_shipment_status(a[0]["id"],"DELIVERED"))[1][0]==409
        return a[0]
shipment=asyncio.run(exercise())
print("PASS concurrent creation + idempotence + invalid transition",key)
cmd={"type":"ShipmentCancelRequested","messageId":str(uuid.uuid4()),"orderId":key,"correlationId":key}
assert compensate(cmd)=="ShipmentCancelled" and compensate(cmd)=="duplicate"
assert s.get_shipment_by_order(key)["status"]=="CANCELLED"
print("PASS compensation + redelivery deduplication")
unknown={**cmd,"messageId":str(uuid.uuid4()),"orderId":key+"-missing"}
assert compensate(unknown)=="ShipmentCancellationRejected"
print("PASS compensation failure outcome")
producer=Producer({"bootstrap.servers":os.getenv("KAFKA_BOOTSTRAP_SERVERS","kafka:19092"),"enable.idempotence":True})
for i in range(30):
    if not relay_one(producer): break
print("PASS outbox delivered to Kafka")
with get_db().connection as c:
    assert c.execute("SELECT count(*) FROM outbox WHERE order_id=%s AND published_at IS NULL",(key,)).fetchone()["count"]==0
print("PASS committed outbox rows marked delivered")
print("TEST_ORDER="+key)
