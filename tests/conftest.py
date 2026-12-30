from pathlib import Path
import sys

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


@pytest.fixture(scope="session")
def signing_key():
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture(autouse=True)
def configure_test_security(request, monkeypatch, tmp_path, signing_key):
    import main
    from security import current_claims

    public_file = tmp_path / "public.pem"
    public_file.write_bytes(signing_key.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo))
    monkeypatch.setenv("JWT_PUBLIC_KEY_FILE", str(public_file))
    monkeypatch.setattr(main.app.state, "jwt_public_key", signing_key.public_key(), raising=False)
    if request.path.name in {"test_shipping.py", "test_http_kafka_failure.py"}:
        main.app.dependency_overrides[current_claims] = lambda: {"sub": "legacy-admin", "role": "ADMIN"}
    yield
    main.app.dependency_overrides.clear()
