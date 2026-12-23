"""At-least-once relay: hold row lock until Kafka confirms delivery."""
import json, os, time
from confluent_kafka import Producer
from database import get_db, initialize_database

def relay_one(producer):
    db = get_db()
    try:
        row = db.execute("SELECT seq,event_id,order_id,payload FROM outbox WHERE published_at IS NULL ORDER BY seq LIMIT 1 FOR UPDATE SKIP LOCKED").fetchone()
        if not row: db.commit(); return False
        payload = json.loads(row["payload"]); payload["sequence"] = row["seq"]
        errors = []
        producer.produce(os.getenv("KAFKA_TOPIC", "ecommerce-events"), key=row["order_id"], value=json.dumps(payload), callback=lambda err,msg: errors.append(err))
        pending = producer.flush(10)
        if pending or not errors or errors[0]: raise RuntimeError(f"Kafka delivery failure: {errors}")
        db.execute("UPDATE outbox SET published_at = now() WHERE event_id = ?", (row["event_id"],)); db.commit()
        return True
    except Exception:
        db.rollback(); raise
    finally: db.close()

def main():
    initialize_database()
    producer = Producer({"bootstrap.servers": os.getenv("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092"), "enable.idempotence": True})
    while True:
        try:
            if not relay_one(producer): time.sleep(1)
        except Exception as e: print("outbox retry:", e, flush=True); time.sleep(3)
if __name__ == "__main__": main()
