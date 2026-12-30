import argparse
import ipaddress
from datetime import datetime, timedelta, timezone
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID


def write_key(path, key):
    path.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    path.chmod(0o600)


def generate(destination):
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=True)
    if any(destination.iterdir()):
        raise RuntimeError("Destination must be empty; existing secrets are never overwritten")
    now = datetime.now(timezone.utc)
    authority_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    authority_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Shipping LAB9 development CA")])
    authority = (x509.CertificateBuilder().subject_name(authority_name).issuer_name(authority_name)
                 .public_key(authority_key.public_key()).serial_number(x509.random_serial_number())
                 .not_valid_before(now - timedelta(minutes=1)).not_valid_after(now + timedelta(days=90))
                 .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
                 .add_extension(x509.KeyUsage(True, False, False, False, False, True, True, False, False), critical=True)
                 .sign(authority_key, hashes.SHA256()))
    write_key(destination / "ca.key", authority_key)
    for service in ("orders", "shipping", "catalog", "localhost", "metrics-server.kube-system.svc"):
        folder = destination / service
        folder.mkdir()
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        names = [x509.DNSName(service)]
        if service == "localhost":
            names.append(x509.IPAddress(ipaddress.ip_address("127.0.0.1")))
        certificate = (x509.CertificateBuilder()
                       .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, service)]))
                       .issuer_name(authority_name).public_key(key.public_key()).serial_number(x509.random_serial_number())
                       .not_valid_before(now - timedelta(minutes=1)).not_valid_after(now + timedelta(days=30))
                       .add_extension(x509.SubjectAlternativeName(names), critical=False)
                       .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
                       .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.CLIENT_AUTH, ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
                       .sign(authority_key, hashes.SHA256()))
        write_key(folder / "tls.key", key)
        (folder / "tls.crt").write_bytes(certificate.public_bytes(serialization.Encoding.PEM))
        (folder / "ca.crt").write_bytes(authority.public_bytes(serialization.Encoding.PEM))
    jwt_folder = destination / "jwt"
    jwt_folder.mkdir()
    jwt_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    write_key(jwt_folder / "private.pem", jwt_key)
    (jwt_folder / "public.pem").write_bytes(jwt_key.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Development only: never use these CAs/keys in production")
    parser.add_argument("destination", nargs="?", default="secrets/lab9")
    generate(parser.parse_args().destination)
    print("Development certificates generated; private keys must remain outside Git and images")
