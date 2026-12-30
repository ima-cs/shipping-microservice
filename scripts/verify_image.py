import argparse
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "docs/lab9-evidence/shipping"
IMAGE = "imaneibnchakroune9/shipping-service:3.0"


def run(*arguments):
    result = subprocess.run(["docker", *arguments], capture_output=True, text=True, timeout=180)
    if result.returncode:
        raise RuntimeError(result.stdout + result.stderr)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--unit", action="store_true")
    parser.add_argument("--revision")
    args = parser.parse_args()
    metadata = json.loads(run("image", "inspect", IMAGE).stdout)[0]
    assert metadata["Os"] == "linux" and metadata["Architecture"] == "amd64"
    if args.revision:
        assert metadata["Config"]["Labels"]["org.opencontainers.image.revision"] == args.revision
    code = "import json,hashlib; from pathlib import Path; import jwt,psycopg,pika,confluent_kafka,ssl; print(json.dumps({str(path.relative_to('/app')):hashlib.sha256(path.read_bytes()).hexdigest() for path in Path('/app').rglob('*') if path.is_file()}))"
    embedded = json.loads(run("run", "--rm", IMAGE, "python", "-c", code).stdout)
    expected = {"requirements.txt", "main.py", "routes.py", "schemas.py", "database.py", "shipping_service.py", "consumer.py", "events.py", "saga.py", "outbox.py", "outbox_worker.py", "migrate_sqlite.py", "security.py", "orders_client.py", "db/schema.sql", "db/seed.sql", "db/postgres.sql"}
    assert set(embedded) == expected, sorted(set(embedded) ^ expected)
    for name, digest in embedded.items():
        assert hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == digest, name
    message = "PASS Linux amd64; JWT/psycopg/Pika/Kafka/SSL imports; explicit Shipping-only file inventory; all files match source SHA256; no private key, secret, DB, cache or Read Model\n"
    if args.revision:
        message += "PASS OCI revision matches final main: " + args.revision + "\n"
    (EVIDENCE / "image-source-check.txt").write_text(message)
    print(message, end="")
    if args.unit:
        result = run("run", "--rm", "-v", str(ROOT / "tests") + ":/app/tests:ro", "-v", str(ROOT / "readmodel.py") + ":/app/readmodel.py:ro", "-v", str(ROOT / ".tools/test-wheels") + ":/wheels:ro", IMAGE, "sh", "-c", "PIP_ROOT_USER_ACTION=ignore pip install --quiet --no-index --find-links=/wheels pytest && python -m pytest -q tests")
        (EVIDENCE / "image-unit-tests.txt").write_text(result.stdout, encoding="utf-8")
        print(result.stdout)
