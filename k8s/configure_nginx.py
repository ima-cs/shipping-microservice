"""Q6/Q7: render nginx.conf from live Pods and refresh only Shipping NGINX."""
import hashlib
import json
import subprocess
from ipaddress import ip_address
from pathlib import Path

HERE = Path(__file__).resolve().parent


def render(pods):
    ready = sorted(
        (p["metadata"]["name"], p["status"]["podIP"])
        for p in pods
        if not p["metadata"].get("deletionTimestamp")
        and p["status"].get("phase") == "Running"
        and any(c["type"] == "Ready" and c["status"] == "True"
                for c in p["status"].get("conditions", []))
    )
    if len(ready) != 3 or len({ip for _, ip in ready}) != 3:
        raise SystemExit("Expected exactly three Ready Shipping Pods with distinct IPs")
    conf = (HERE / "nginx.conf").read_text()
    for slot, (name, address) in zip("EDC", ready):
        ip = ip_address(address)
        print(slot, name, ip)
        conf = conf.replace("POD_" + slot, f"[{ip}]" if ip.version == 6 else str(ip))
    return conf


def kubectl(*args, data=None):
    return subprocess.check_output(["kubectl", *args], input=data, text=True)


if __name__ == "__main__":
    pods = json.loads(kubectl("get", "pods", "-l", "app=shipping", "-o", "json"))
    conf = render(pods["items"])
    cm = {"apiVersion": "v1", "kind": "ConfigMap",
          "metadata": {"name": "shipping-nginx-conf"}, "data": {"nginx.conf": conf}}
    print(kubectl("apply", "-f", "-", data=json.dumps(cm)))
    # A subPath mount needs a new Pod when the upstream addresses change.
    manifest = (HERE / "nginx.yaml").read_text().replace(
        "CONFIG_SHA256", hashlib.sha256(conf.encode()).hexdigest()
    )
    print(kubectl("apply", "-f", "-", data=manifest))
    print(kubectl("rollout", "status", "deployment/shipping-nginx", "--timeout=120s"))
