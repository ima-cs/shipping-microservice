import pytest

from orders_client import client_options


@pytest.mark.parametrize("url", ["http://orders:8084", "http://example.org", "ftp://orders", "https://orders:8444"])
def test_refuses_insecure_or_unconfigured_orders(url, monkeypatch):
    monkeypatch.delenv("ORDERS_TLS_DIR", raising=False)
    with pytest.raises((RuntimeError, KeyError)):
        client_options(url)


def test_loopback_sidecar_is_supported():
    options = client_options("http://127.0.0.1:9084")
    assert options == {"trust_env": False, "follow_redirects": False}
