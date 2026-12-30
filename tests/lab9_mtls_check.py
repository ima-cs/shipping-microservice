import os
import ssl
from pathlib import Path

import httpx

root = Path("/test-secrets")
order_id = os.environ["TEST_ORDER"]


def context(identity=None, rogue=False):
    verify = ssl.create_default_context(cafile=str(root / "lab9/orders/ca.crt"))
    if identity:
        folder = root / ("rogue" if rogue else "lab9") / identity
        verify.load_cert_chain(folder / "tls.crt", folder / "tls.key")
    return verify


def request(verify, host="orders", method="GET", body=None):
    with httpx.Client(verify=verify, trust_env=False, timeout=5) as client:
        return client.request(method, f"https://{host}:8444/api/orders/{order_id}" + ("/status" if method == "PATCH" else ""), json=body)


assert request(context("shipping")).status_code == 200
print("PASS mTLS trusted shipping certificate -> real Orders 200", flush=True)
for label, verify, host in [
    ("no client certificate", context(), "orders"),
    ("untrusted client CA", context("shipping", rogue=True), "orders"),
    ("wrong server identity", context("shipping"), os.environ["ORDERS_IP"]),
]:
    try:
        request(verify, host)
    except httpx.TransportError as error:
        if label == "wrong server identity":
            assert "CERTIFICATE_VERIFY_FAILED" in str(error) and ("mismatch" in str(error).lower() or "not valid" in str(error).lower()), str(error)
        print("PASS mTLS rejects " + label, flush=True)
    else:
        raise AssertionError("TLS unexpectedly accepted: " + label)
assert request(context("catalog")).status_code == 403
print("PASS mTLS trusted but unauthorized catalog identity -> 403", flush=True)
assert request(context("shipping"), method="PATCH", body={"status": "PAID"}).status_code == 403
print("PASS shipping certificate cannot change Orders status to PAID", flush=True)
