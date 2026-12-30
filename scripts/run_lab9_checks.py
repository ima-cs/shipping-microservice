import concurrent.futures
import json
import os
import subprocess
import sys
import time
import uuid
from pathlib import Path

import httpx
import jwt

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "docs/lab9-evidence/shipping"
EVIDENCE.mkdir(parents=True, exist_ok=True)
lines = []


def record(text):
    print(text, flush=True)
    lines.append(text)


def docker(*arguments, data=None):
    result = subprocess.run(["docker", *arguments], input=data, text=True, capture_output=True, check=True)
    return result.stdout.strip()


def sql(container, user, database, statement):
    return docker("exec", "-i", container, "psql", "-U", user, "-d", database, "-v", "ON_ERROR_STOP=1", "-At", data=statement)


def run():
    key = uuid.uuid4().hex
    password = uuid.uuid4().hex
    auth = httpx.Client(base_url="http://127.0.0.1:38081", timeout=10)
    accounts = {}
    for name in ("alice", "bob", "admin"):
        email = f"lab9-{name}-{key}@example.test"
        response = auth.post("/api/auth/register", json={"name": name, "email": email, "password": password})
        assert response.status_code == 201, response.status_code
        user_id = response.json()["id"]
        if name == "admin":
            sql("shipping-lab9-auth-db-1", "auth", "auth", f"UPDATE users SET role='ADMIN' WHERE id='{user_id}';")
        login = auth.post("/api/auth/login", json={"email": email, "password": password})
        assert login.status_code == 200
        accounts[name] = {"sub": user_id, "token": login.json()["token"], "email": email, "password": password}
    record("PASS real collective Auth register/login: RS256 CUSTOMER and ADMIN JWTs (not recorded)")
    order_id = "lab9-" + key
    statement = f"INSERT INTO orders(id,user_id,customer_name,customer_address,customer_city,total,status,created_at) VALUES ('{order_id}','{accounts['alice']['sub']}','LAB9 Test','Test address','Rabat',1,'PAID',now());"
    sql("shipping-lab9-orders-db-1", "orders", "orders", statement)
    record("SETUP dedicated PAID test order seeded in isolated real Orders PostgreSQL; no payment simulated as real")
    public_claims = {"sub": accounts["admin"]["sub"], "role": "ADMIN", "iss": "auth-service", "aud": "msoa-api", "iat": int(time.time()), "exp": int(time.time()) + 300}
    private_key = (ROOT / "secrets/lab9/jwt/private.pem").read_bytes()
    variants = {"missing": None, "malformed": "invalid", "expired": jwt.encode({**public_claims, "exp": int(time.time()) - 60}, private_key, algorithm="RS256"), "wrong-issuer": jwt.encode({**public_claims, "iss": "wrong"}, private_key, algorithm="RS256"), "wrong-audience": jwt.encode({**public_claims, "aud": "wrong"}, private_key, algorithm="RS256"), "wrong-signature": jwt.encode(public_claims, (ROOT / "secrets/rogue/jwt/private.pem").read_bytes(), algorithm="RS256")}
    clients = {"direct": httpx.Client(base_url="http://127.0.0.1:38086", timeout=15), "gateway": httpx.Client(base_url="http://127.0.0.1:38080", timeout=15)}
    registry_secret = next(line.split("=", 1)[1] for line in (ROOT / "secrets/runtime.env").read_text(encoding="utf-8-sig").splitlines() if line.startswith("POSTGRES_PASSWORD="))
    registration = clients["gateway"].post("/registry/register", headers={"X-Registry-Token": registry_secret}, json={"name": "shipping-service", "address": "http://shipping:8086"})
    assert registration.status_code == 200
    for route, client in clients.items():
        for label, value in variants.items():
            response = client.get("/api/shipments", headers={"Authorization": "Bearer " + value} if value else {})
            assert response.status_code == 401, (route, label, response.status_code)
            record(f"PASS JWT {route} {label} -> 401")
        response = client.get("/api/shipments", headers={"Authorization": "Bearer " + accounts["alice"]["token"]})
        assert response.status_code == 403
        record(f"PASS JWT {route} CUSTOMER global list -> 403")
        response = client.get("/api/shipments", headers={"Authorization": "Bearer " + accounts["admin"]["token"]})
        assert response.status_code == 200
        record(f"PASS JWT {route} real Auth ADMIN -> 200")
    client = clients["direct"]
    alice = {"Authorization": "Bearer " + accounts["alice"]["token"]}
    admin = {"Authorization": "Bearer " + accounts["admin"]["token"]}
    body = {"orderId": order_id, "address": {"name": "LAB9 Test", "address": "Test address", "city": "Rabat"}}
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:
        responses = list(executor.map(lambda attempt: client.post("/api/shipments", headers=alice, json=body), range(2)))
    assert sorted(response.status_code for response in responses) == [200, 201], [(response.status_code, response.text) for response in responses]
    shipment_id = responses[0].json()["id"]
    assert responses[1].json()["id"] == shipment_id
    record("PASS authenticated concurrent creation through real Shipping -> real Orders mTLS; one shipment (201/200)")
    for route, connection in clients.items():
        assert connection.get("/api/shipments/order/" + order_id, headers=alice).status_code == 200
        assert connection.get("/api/shipments/order/" + order_id, headers={"Authorization": "Bearer " + accounts["bob"]["token"]}).status_code == 403
        record(f"PASS ownership {route}: owner 200, other customer 403")
    assert client.patch(f"/api/shipments/{shipment_id}/status", headers=alice, json={"status": "SHIPPED"}).status_code == 403
    for status in ("SHIPPED", "IN_TRANSIT", "DELIVERED"):
        response = client.patch(f"/api/shipments/{shipment_id}/status", headers=admin, json={"status": status})
        assert response.status_code == 200, (status, response.text)
    record("PASS status progression PREPARING -> SHIPPED -> IN_TRANSIT -> DELIVERED with Orders mTLS synchronization")
    orders_ip = json.loads(docker("inspect", "shipping-lab9-orders-1"))[0]["NetworkSettings"]["Networks"]["shipping-lab9_default"]["IPAddress"]
    result = docker("run", "--rm", "-i", "--network", "shipping-lab9_default", "-v", str(ROOT / "secrets") + ":/test-secrets:ro", "-e", "TEST_ORDER=" + order_id, "-e", "ORDERS_IP=" + orders_ip, "imaneibnchakroune9/shipping-service:3.0", "python", "-", data=(ROOT / "tests/lab9_mtls_check.py").read_text())
    record(result)
    broker_order = order_id + "-rabbit"
    sql("shipping-lab9-orders-db-1", "orders", "orders", statement.replace(order_id, broker_order))
    docker("cp", str(ROOT / "tests/lab9_brokers_check.py"), "shipping-lab9-shipping-1:/tmp/lab9_brokers_check.py")
    result = docker("exec", "-i", "-e", "PYTHONPATH=/app", "shipping-lab9-shipping-1", "python", "/tmp/lab9_brokers_check.py", data=json.dumps({"orderId": broker_order, "token": accounts["admin"]["token"]}))
    record(result)
    docker("restart", "shipping-lab9-shipping-1")
    for attempt in range(60):
        try:
            response = client.get("/api/shipments/order/" + order_id, headers=alice)
            if response.status_code == 200:
                break
        except httpx.TransportError:
            pass
        time.sleep(1)
    assert response.json()["status"] == "DELIVERED"
    record("PASS PostgreSQL persistence after Shipping restart; real Orders ownership verification remains functional")
    credentials = {"accounts": accounts, "orderId": order_id, "shipmentId": shipment_id}
    (ROOT / "secrets/test-session.json").write_text(json.dumps(credentials))
    record("Tokens and test credentials retained only under ignored secrets/ for follow-up checks")


if __name__ == "__main__":
    try:
        run()
    finally:
        (EVIDENCE / "jwt-mtls-http.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
