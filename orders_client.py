import os
import ssl
from pathlib import Path
from urllib.parse import urlparse


def client_options(url):
    parsed = urlparse(url)
    if parsed.scheme == "https":
        directory = Path(os.environ["ORDERS_TLS_DIR"])
        context = ssl.create_default_context(cafile=str(directory / "ca.crt"))
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        context.load_cert_chain(directory / "tls.crt", directory / "tls.key")
        return {"verify": context, "trust_env": False, "follow_redirects": False}
    if parsed.scheme == "http" and parsed.hostname in {"127.0.0.1", "localhost", "::1"}:
        return {"trust_env": False, "follow_redirects": False}
    raise RuntimeError("Orders requires HTTPS mTLS or a loopback-only mTLS sidecar")
