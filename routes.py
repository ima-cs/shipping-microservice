import logging
import sqlite3
try:
    import psycopg
    DATABASE_ERRORS = (sqlite3.OperationalError, psycopg.OperationalError)
except ImportError:
    DATABASE_ERRORS = (sqlite3.OperationalError,)

from fastapi import APIRouter, Response, Depends
from fastapi.responses import JSONResponse

from schemas import ShipmentCreate, ShipmentStatusUpdate
import shipping_service
from security import current_claims, require_admin, require_order_owner

router = APIRouter(prefix="/api/shipments")


@router.get("")
def list_shipments(claims: dict = Depends(require_admin)):
    """GET /api/shipments — list all shipments."""
    return shipping_service.list_shipments()


@router.get("/order/{order_id}")
async def get_shipment_by_order(order_id: str, claims: dict = Depends(current_claims)):
    """GET /api/shipments/order/{orderId} — shipment for a specific order."""
    await require_order_owner(order_id, claims)
    shipment = shipping_service.get_shipment_by_order(order_id)
    if not shipment:
        return JSONResponse(status_code=404, content={"message": f"No shipment found for order {order_id}"})
    return shipment


@router.post("", status_code=201, responses={200: {"description": "Existing shipment"}})
async def create_shipment(body: ShipmentCreate, response: Response, claims: dict = Depends(current_claims)):
    """POST /api/shipments — create a shipment."""
    if not body.orderId or not body.orderId.strip():
        return JSONResponse(status_code=400, content={"message": "orderId is required"})
    if not body.address.name or not body.address.name.strip():
        return JSONResponse(status_code=400, content={"message": "address.name is required"})
    if not body.address.address or not body.address.address.strip():
        return JSONResponse(status_code=400, content={"message": "address.address is required"})
    if not body.address.city or not body.address.city.strip():
        return JSONResponse(status_code=400, content={"message": "address.city is required"})

    await require_order_owner(body.orderId.strip(), claims)
    address_dict = {
        "name": body.address.name.strip(),
        "address": body.address.address.strip(),
        "city": body.address.city.strip(),
    }

    try:
        shipment, error, created = await shipping_service.create_shipment(body.orderId.strip(), address_dict)
    except DATABASE_ERRORS:
        logging.getLogger("uvicorn.error").exception("SQLite unavailable while creating shipment")
        return JSONResponse(status_code=503, content={"message": "Shipping database is unavailable"})

    if error:
        status_code, detail = error
        return JSONResponse(status_code=status_code, content=detail)

    if not created:
        response.status_code = 200
    return shipment


@router.patch("/{shipment_id}/status")
async def update_status(shipment_id: str, body: ShipmentStatusUpdate, claims: dict = Depends(require_admin)):
    """PATCH /api/shipments/{id}/status — advance shipment status."""
    if not body.status or not body.status.strip():
        return JSONResponse(status_code=400, content={"message": "status is required"})

    shipment, error = await shipping_service.update_shipment_status(shipment_id, body.status.strip())

    if error:
        status_code, detail = error
        return JSONResponse(status_code=status_code, content=detail)

    return shipment

