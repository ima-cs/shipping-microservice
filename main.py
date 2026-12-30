import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from routes import router
from events import close_producer
from consumer import ShippingConsumer
from database import initialize_database
from security import load_public_key
from orders_client import client_options
from shipping_service import ORDERS_URL


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.jwt_public_key = load_public_key()
    client_options(ORDERS_URL)
    await asyncio.to_thread(initialize_database)
    consumer = ShippingConsumer()
    consumer.start()
    try:
        yield
    finally:
        await asyncio.to_thread(consumer.stop)
        await asyncio.to_thread(close_producer)


app = FastAPI(
    title="Shipping Service",
    version="3.0.0",
    lifespan=lifespan,
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://localhost:5174",
        "http://localhost:5175",
        "http://127.0.0.1:5173",
        "http://127.0.0.1:5174",
        "http://127.0.0.1:5175",
    ],
    allow_methods=["GET", "POST", "PATCH", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization"],
    allow_credentials=True,
)

# Routes
app.include_router(router)


@app.get("/health")
def health():
    return {"status": "UP"}


@app.get("/ready")
def ready():
    from contextlib import closing
    from database import get_db

    try:
        with closing(get_db()) as connection:
            connection.execute("SELECT 1").fetchone()
        return {"status": "READY"}
    except Exception:
        return JSONResponse(status_code=503, content={"status": "NOT_READY"})


# Error handlers
@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request, exc):
    """Missing/invalid fields -> 400 {"message": "..."}."""
    first = exc.errors()[0] if exc.errors() else {}
    field = ".".join(
        str(part) for part in first.get("loc", ()) if part != "body"
    )
    message = first.get("msg", "Invalid request")

    return JSONResponse(
        status_code=400,
        content={"message": f"{field}: {message}" if field else message},
    )


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(request, exc):
    """Return {"message": "..."} instead of FastAPI's default {"detail": "..."}."""
    message = exc.detail if isinstance(exc.detail, str) else "Request failed"

    return JSONResponse(
        status_code=exc.status_code,
        content={"message": message},
        headers=exc.headers,
    )


@app.exception_handler(Exception)
async def generic_exception_handler(request, exc):
    return JSONResponse(
        status_code=500,
        content={"message": "Internal server error"},
    )


# Run
if __name__ == "__main__":
    import uvicorn

    print("[shipping] Starting on port 8086...")
    uvicorn.run(app, host="0.0.0.0", port=8086)
