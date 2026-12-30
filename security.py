import os
from pathlib import Path

import jwt
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPublicKey
from cryptography.hazmat.primitives.serialization import load_pem_public_key
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

bearer = HTTPBearer(auto_error=False)
ISSUER = "auth-service"
AUDIENCE = "msoa-api"


def load_public_key():
    path = os.getenv("JWT_PUBLIC_KEY_FILE")
    if not path:
        raise RuntimeError("JWT_PUBLIC_KEY_FILE is required")
    key = load_pem_public_key(Path(path).read_bytes())
    if not isinstance(key, RSAPublicKey) or key.key_size < 2048:
        raise RuntimeError("Auth RSA public key must be at least 2048 bits")
    return key


def current_claims(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
):
    if credentials is None:
        raise HTTPException(401, "Authentication required", headers={"WWW-Authenticate": "Bearer"})
    try:
        claims = jwt.decode(
            credentials.credentials,
            request.app.state.jwt_public_key,
            algorithms=["RS256"],
            issuer=ISSUER,
            audience=AUDIENCE,
            leeway=10,
            options={"require": ["sub", "iss", "aud", "exp", "iat"]},
        )
        if not isinstance(claims["sub"], str) or not claims["sub"].strip():
            raise jwt.InvalidTokenError("Empty subject")
    except jwt.InvalidTokenError:
        raise HTTPException(401, "Invalid or expired token", headers={"WWW-Authenticate": 'Bearer error="invalid_token"'})
    if claims.get("role") not in {"CUSTOMER", "ADMIN"}:
        raise HTTPException(403, "Insufficient permissions")
    return claims


def require_admin(claims: dict = Depends(current_claims)):
    if claims["role"] != "ADMIN":
        raise HTTPException(403, "Insufficient permissions")
    return claims


async def require_order_owner(order_id: str, claims: dict):
    if claims["role"] == "ADMIN":
        return
    from shipping_service import _fetch_order

    order, error = await _fetch_order(order_id)
    if error or not order or order.get("userId") != claims["sub"]:
        raise HTTPException(403, "Order ownership could not be verified")
