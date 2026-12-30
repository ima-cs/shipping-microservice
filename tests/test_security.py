import asyncio
import time
from unittest.mock import AsyncMock

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

import main
import shipping_service
from security import load_public_key


def token(signing_key, **changes):
    claims = {"sub": "alice", "role": "ADMIN", "iss": "auth-service", "aud": "msoa-api", "iat": int(time.time()), "exp": int(time.time()) + 300}
    claims.update(changes)
    return jwt.encode(claims, signing_key, algorithm="RS256")


def call(path, authorization=None, method="GET", body=None):
    async def exercise():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app), base_url="http://direct-shipping") as client:
            return await client.request(method, path, headers={"Authorization": authorization} if authorization else {}, json=body)
    return asyncio.run(exercise())


@pytest.mark.parametrize("variant", ["missing", "garbage", "expired", "signature", "issuer", "audience", "future", "no-exp", "algorithm", "empty-sub"])
def test_rejects_invalid_credentials(variant, signing_key):
    value = token(signing_key)
    if variant == "missing":
        value = None
    elif variant == "garbage":
        value = "garbage"
    elif variant == "expired":
        value = token(signing_key, exp=int(time.time()) - 60)
    elif variant == "signature":
        value = token(rsa.generate_private_key(public_exponent=65537, key_size=2048))
    elif variant == "issuer":
        value = token(signing_key, iss="other")
    elif variant == "audience":
        value = token(signing_key, aud="other")
    elif variant == "future":
        value = token(signing_key, nbf=int(time.time()) + 300)
    elif variant == "no-exp":
        value = jwt.encode({"sub": "alice", "iss": "auth-service", "aud": "msoa-api", "iat": int(time.time())}, signing_key, algorithm="RS256")
    elif variant == "algorithm":
        value = jwt.encode({"sub": "alice", "exp": int(time.time()) + 300}, "test-only-untrusted-key-with-32-bytes", algorithm="HS256")
    elif variant == "empty-sub":
        value = token(signing_key, sub="")
    response = call("/api/shipments", "Bearer " + value if value else None)
    assert response.status_code == 401
    assert "www-authenticate" in response.headers


def test_permissions_and_direct_access(signing_key, monkeypatch):
    monkeypatch.setattr(shipping_service, "list_shipments", lambda: [])
    assert call("/api/shipments", "Bearer " + token(signing_key)).status_code == 200
    assert call("/api/shipments", "Bearer " + token(signing_key, role="CUSTOMER")).status_code == 403
    assert call("/api/shipments", "Bearer " + token(signing_key, role="PARTNER", scope="inventory:read")).status_code == 403
    assert call("/health").status_code == 200


@pytest.mark.parametrize("owner,error,status", [("alice", None, 200), ("bob", None, 403), (None, None, 403), ("alice", (503, {}), 403)])
def test_order_ownership_fail_closed(owner, error, status, signing_key, monkeypatch):
    monkeypatch.setattr(shipping_service, "_fetch_order", AsyncMock(return_value=({"status": "PAID", "userId": owner}, error)))
    monkeypatch.setattr(shipping_service, "get_shipment_by_order", lambda order_id: {"id": "s1"})
    assert call("/api/shipments/order/o1", "Bearer " + token(signing_key, role="CUSTOMER")).status_code == status


def test_customer_cannot_change_status(signing_key):
    response = call("/api/shipments/s1/status", "Bearer " + token(signing_key, role="CUSTOMER"), "PATCH", {"status": "SHIPPED"})
    assert response.status_code == 403


def test_missing_public_key_fails_startup(monkeypatch):
    monkeypatch.delenv("JWT_PUBLIC_KEY_FILE")
    with pytest.raises(RuntimeError):
        load_public_key()
