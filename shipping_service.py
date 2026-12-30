import uuid
import os
import secrets
import string
from datetime import datetime, timezone

import httpx
from starlette.concurrency import run_in_threadpool

from database import get_db
from events import publish_event
from outbox import enqueue
from orders_client import client_options

ORDERS_URL = os.environ.get("ORDERS_URL", "http://127.0.0.1:9084")
TIMEOUT = 5.0  # seconds

# Valid status transitions (current -> allowed next)
VALID_TRANSITIONS = {
    "PREPARING": "SHIPPED",
    "SHIPPED": "IN_TRANSIT",
    "IN_TRANSIT": "DELIVERED",
}

# Shipment statuses that must also be written on the order in Orders service
ORDER_STATUS_FOR_SHIPMENT = {"SHIPPED", "DELIVERED"}


async def _set_order_status(order_id: str, status: str):
    """PATCH the order status in Orders. Returns None on success, or (status_code, body) on failure."""
    try:
        async with httpx.AsyncClient(timeout=TIMEOUT, **client_options(ORDERS_URL)) as client:
            resp = await client.patch(
                f"{ORDERS_URL}/api/orders/{order_id}/status",
                json={"status": status},
            )
    except httpx.TransportError:
        return 503, {
            "message": "Orders service is unavailable, shipment status was not changed"
        }

    if resp.status_code in (200, 204):
        return None
    if resp.status_code == 409:
        return 409, {
            "message": f"Order {order_id} cannot move to {status}, shipment status was not changed"
        }
    return 502, {
        "message": f"Orders service could not set order {order_id} to {status}"
    }


def _generate_tracking_number():
    """Generate a unique tracking number like MSOA-7F3K2A."""
    chars = string.ascii_uppercase + string.digits
    code = "".join(secrets.choice(chars) for _ in range(6))
    return f"MSOA-{code}"


def _row_to_dict(row):
    """Convert a sqlite3.Row to a camelCase dict with nested address."""
    return {
        "id": row["id"],
        "orderId": row["order_id"],
        "address": {
            "name": row["recipient_name"],
            "address": row["address"],
            "city": row["city"],
        },
        "trackingNumber": row["tracking_number"],
        "status": row["status"],
        "createdAt": row["created_at"],
        "updatedAt": row["updated_at"],
    }


def list_shipments():
    """Return all shipments."""
    conn = get_db()
    try:
        rows = conn.execute(
            "SELECT * FROM shipments ORDER BY created_at DESC"
        ).fetchall()
        return [_row_to_dict(row) for row in rows]
    finally:
        conn.close()


def get_shipment_by_order(order_id: str):
    """Return the shipment for a given order, or None."""
    conn = get_db()
    try:
        row = conn.execute(
            "SELECT * FROM shipments WHERE order_id = ?",
            (order_id,),
        ).fetchone()
        return _row_to_dict(row) if row else None
    finally:
        conn.close()


def get_shipment_by_id(shipment_id: str):
    """Return a shipment by its id, or None."""
    conn = get_db()
    try:
        row = conn.execute(
            "SELECT * FROM shipments WHERE id = ?",
            (shipment_id,),
        ).fetchone()
        return _row_to_dict(row) if row else None
    finally:
        conn.close()


async def _fetch_order(order_id: str):
    """GET the order from Orders service. Returns (order, None) or (None, error_tuple)."""
    try:
        async with httpx.AsyncClient(timeout=TIMEOUT, **client_options(ORDERS_URL)) as client:
            resp = await client.get(
                f"{ORDERS_URL}/api/orders/{order_id}"
            )
    except httpx.TransportError:
        return None, (503, {"message": "Orders service is unavailable"})

    if resp.status_code == 404:
        return None, (404, {"message": f"Order {order_id} not found"})
    if resp.status_code != 200:
        return None, (
            502,
            {"message": "Unexpected response from Orders service"},
        )

    try:
        order = resp.json()
        if isinstance(order, dict) and isinstance(order.get("status"), str):
            return order, None
    except ValueError:
        pass
    return None, (502, {"message": "Invalid response from Orders service"})


async def create_shipment(order_id: str, address: dict):
    """Return (shipment, error, created) after resolving concurrent requests."""
    existing = await run_in_threadpool(get_shipment_by_order, order_id)
    if existing:
        return existing, None, False

    order, error = await _fetch_order(order_id)
    if error is None and order.get("status") != "PAID":
        error = (
            409,
            {
                "message": (
                    f"Order {order_id} is not paid "
                    f"(current: {order.get('status')})"
                )
            },
        )

    if error:
        # Another caller may have saved a shipment while this request awaited Orders.
        existing = await run_in_threadpool(get_shipment_by_order, order_id)
        if existing:
            return existing, None, False
        return None, error, False

    shipment, created = await run_in_threadpool(_save_shipment, order_id, address)
    return shipment, None, created


def _save_shipment(order_id: str, address: dict):
    conn = get_db()
    try:
        shipment_id = f"shipment-{uuid.uuid4().hex[:8]}"
        tracking = _generate_tracking_number()
        now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

        cursor = conn.execute(
            """INSERT INTO shipments
               (id, order_id, recipient_name, address, city, tracking_number, status, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, 'PREPARING', ?, ?)
               ON CONFLICT(order_id) DO NOTHING""",
            (
                shipment_id,
                order_id,
                address["name"],
                address["address"],
                address["city"],
                tracking,
                now,
                now,
            ),
        )
        row = conn.execute(
            "SELECT * FROM shipments WHERE order_id = ?", (order_id,)
        ).fetchone()
        shipment = _row_to_dict(row)
        if cursor.rowcount and os.getenv("DATABASE_URL"):
            enqueue(conn, "ShipmentCreated", shipment, None)
        conn.commit()
    finally:
        conn.close()

    if cursor.rowcount == 0:
        return shipment, False

    if not os.getenv("DATABASE_URL"):
        publish_event(
        event_type="ShipmentCreated",
        source="shipping",
        order_id=order_id,
        data={
            "shipmentId": shipment_id,
            "trackingNumber": tracking,
            "city": address["city"],
        },
    )

    return shipment, True


async def update_shipment_status(shipment_id: str, new_status: str):
    """
    Advance the shipment to the next status.
    Only sequential transitions are allowed:
    PREPARING -> SHIPPED -> IN_TRANSIT -> DELIVERED.

    The shipment must stay consistent with its order:
    a cancelled order never moves forward.

    Returns (shipment_dict, None) on success or (None, error_tuple) on failure.
    """
    shipment = get_shipment_by_id(shipment_id)
    if not shipment:
        return None, (
            404,
            {"message": f"Shipment {shipment_id} not found"},
        )

    current_status = shipment["status"]

    # Check if transition is valid
    expected_next = VALID_TRANSITIONS.get(current_status)

    if expected_next is None:
        return None, (
            409,
            {
                "message": (
                    f"Shipment is already {current_status}, "
                    "no further transitions allowed"
                )
            },
        )

    if new_status != expected_next:
        return None, (
            409,
            {
                "message": (
                    f"Cannot transition from {current_status} to {new_status}. "
                    f"Expected: {expected_next}"
                )
            },
        )

    # Ask Orders for the current order status
    order, error = await _fetch_order(shipment["orderId"])
    if error:
        return None, error

    if order.get("status") == "CANCELLED":
        return None, (
            409,
            {
                "message": (
                    f"Order {shipment['orderId']} is cancelled, "
                    f"shipment cannot move to {new_status}"
                )
            },
        )

    # Keep the order in sync: SHIPPED and DELIVERED are also order statuses.
    # Orders is updated first, so a shipped order can no longer be cancelled.
    if (
        new_status in ORDER_STATUS_FOR_SHIPMENT
        and order.get("status") != new_status
    ):
        error = await _set_order_status(shipment["orderId"], new_status)
        if error:
            return None, error

    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    conn = get_db()
    try:
        # "AND status = ?" makes sure nobody changed the shipment
        # while we were calling Orders.
        cur = conn.execute(
            """UPDATE shipments
               SET status = ?, updated_at = ?
               WHERE id = ? AND status = ?""",
            (new_status, now, shipment_id, current_status),
        )
        if cur.rowcount and os.getenv("DATABASE_URL"):
            snapshot = dict(shipment, status=new_status, updatedAt=now)
            enqueue(conn, "ShipmentStatusChanged", snapshot, current_status)
        conn.commit()
    finally:
        conn.close()

    if cur.rowcount == 0:
        return None, (
            409,
            {
                "message": (
                    f"Shipment {shipment_id} was updated by another request, "
                    "please retry"
                )
            },
        )

    shipment["status"] = new_status
    shipment["updatedAt"] = now

    # Publish only after the SQLite update succeeds
    if not os.getenv("DATABASE_URL"):
        publish_event(
        event_type="ShipmentStatusChanged",
        source="shipping",
        order_id=shipment["orderId"],
        data={
            "shipmentId": shipment_id,
            "from": current_status,
            "to": new_status,
        },
    )

    return shipment, None
