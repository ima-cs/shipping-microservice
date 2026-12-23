"""Copy SQLite rows transactionally; identical rows are safe on retry, conflicts abort."""
import argparse, os, sqlite3
from contextlib import closing
from database import get_db, initialize_database

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("sqlite_file")
    args = parser.parse_args()
    if not os.environ.get("DATABASE_URL"): raise SystemExit("DATABASE_URL is required")
    initialize_database()
    with closing(sqlite3.connect("file:" + os.path.abspath(args.sqlite_file).replace("\\", "/") + "?mode=ro", uri=True)) as source:
        rows = source.execute("SELECT id,order_id,recipient_name,address,city,tracking_number,status,created_at,updated_at FROM shipments").fetchall()
    columns = "id,order_id,recipient_name,address,city,tracking_number,status,created_at,updated_at"
    db = get_db()
    try:
        inserted = 0
        for row in rows:
            old = db.execute("SELECT " + columns + " FROM shipments WHERE id = ?", (row[0],)).fetchone()
            if old:
                if tuple(old.values()) != row: raise ValueError("Conflicting id: " + row[0])
                continue
            db.execute("INSERT INTO shipments (" + columns + ") VALUES (?,?,?,?,?,?,?,?,?)", row)
            from outbox import enqueue
            snapshot = {"id": row[0], "orderId": row[1], "address": {"city": row[4]}, "trackingNumber": row[5], "status": row[6]}
            enqueue(db, "ShipmentCreated", snapshot, None)
            inserted += 1
        db.commit()
        print(f"SQLite rows: {len(rows)}; inserted: {inserted}; identical: {len(rows)-inserted}")
    except Exception:
        db.rollback(); raise
    finally: db.close()
if __name__ == "__main__": main()
