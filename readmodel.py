"""Shipping-only Kafka projection and dashboard API; one consumer process per read DB."""
import json, os, sqlite3, threading
from contextlib import asynccontextmanager
from fastapi import FastAPI

DB = os.getenv("READ_MODEL_PATH", "readmodel/shipping-read.db")
def connect():
    os.makedirs(os.path.dirname(os.path.abspath(DB)), exist_ok=True)
    c = sqlite3.connect(DB, timeout=10); c.row_factory = sqlite3.Row
    c.execute("PRAGMA journal_mode=WAL")
    c.executescript("CREATE TABLE IF NOT EXISTS seen(event_id TEXT PRIMARY KEY); CREATE TABLE IF NOT EXISTS projection(shipment_id TEXT PRIMARY KEY, order_id TEXT NOT NULL, status TEXT NOT NULL, city TEXT NOT NULL, tracking TEXT NOT NULL, seq INTEGER NOT NULL);")
    return c

def apply(event):
    if event.get("source") != "shipping" or event.get("eventType") not in ("ShipmentCreated", "ShipmentStatusChanged"): return False
    if not event.get("sequence"): return False  # legacy events do not carry a reliable snapshot/version
    d=event["data"]
    with connect() as c:
        inserted=c.execute("INSERT OR IGNORE INTO seen VALUES (?)", (event["eventId"],)).rowcount
        if inserted:
            c.execute("""INSERT INTO projection VALUES (?,?,?,?,?,?) ON CONFLICT(shipment_id) DO UPDATE SET order_id=excluded.order_id,status=excluded.status,city=excluded.city,tracking=excluded.tracking,seq=excluded.seq WHERE excluded.seq > projection.seq""", (d["shipmentId"], event["orderId"], d["status"], d["city"], d["trackingNumber"], event["sequence"]))
    return bool(inserted)

def consume(stop):
    from confluent_kafka import Consumer
    c=Consumer({"bootstrap.servers":os.getenv("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092"),"group.id":os.getenv("READ_MODEL_GROUP", "shipping-dashboard-v1"),"auto.offset.reset":"earliest","enable.auto.commit":False})
    c.subscribe([os.getenv("KAFKA_TOPIC", "ecommerce-events")])
    try:
        while not stop.is_set():
            msg=c.poll(1)
            if msg is None: continue
            if msg.error(): print("Kafka:",msg.error(),flush=True); continue
            try:
                apply(json.loads(msg.value())); c.commit(message=msg, asynchronous=False)
            except Exception as exc:
                print("Projection error; retry without committing:",exc,flush=True)
                break
    finally: c.close()

@asynccontextmanager
async def lifespan(app):
    connect().close(); stop=threading.Event(); thread=threading.Thread(target=consume,args=(stop,),daemon=True); thread.start()
    yield
    stop.set(); thread.join(timeout=5)
app=FastAPI(title="Shipping dashboard",lifespan=lifespan)
@app.get("/api/dashboard/shipping")
def dashboard():
    with connect() as c:
        statuses={r["status"]:r["n"] for r in c.execute("SELECT status, count(*) n FROM projection GROUP BY status")}
        rows=[dict(r) for r in c.execute("SELECT shipment_id,order_id,status,city,tracking FROM projection ORDER BY shipment_id")]
    return {"total":len(rows),"byStatus":statuses,"shipments":rows}
