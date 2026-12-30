import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KUBECTL = ["kubectl", "--kubeconfig", str(ROOT / ".tools/kubeconfig")]
NAMESPACE = "shipping-lab9"


def command(arguments, data=None):
    return subprocess.run(arguments, input=data, text=True, check=True, capture_output=True).stdout


def apply(document):
    print(command(KUBECTL + ["apply", "-f", "-"], json.dumps(document)).strip())


def metadata(name):
    return {"name": name, "namespace": NAMESPACE}


def secret(name, values):
    apply({"apiVersion": "v1", "kind": "Secret", "metadata": metadata(name), "type": "Opaque", "stringData": values})


if __name__ == "__main__":
    apply({"apiVersion": "v1", "kind": "Namespace", "metadata": {"name": NAMESPACE}})
    node = json.loads(command(["docker", "inspect", "shipping-lab9-control-plane"]))[0]
    if "shipping-lab9_default" not in node["NetworkSettings"]["Networks"]:
        command(["docker", "network", "connect", "shipping-lab9_default", "shipping-lab9-control-plane"])
    settings = json.loads(command(["docker", "inspect", "shipping-lab9-shipping-1"]))[0]
    environment = dict(value.split("=", 1) for value in settings["Config"]["Env"])
    secret("shipping-database", {"database-url": environment["DATABASE_URL"]})
    secret("shipping-brokers", {"rabbitmq-url": environment["RABBITMQ_URL"]})
    secret("shipping-auth", {"public.pem": (ROOT / "secrets/lab9/jwt/public.pem").read_text()})
    secret("shipping-orders-client", {name: (ROOT / "secrets/lab9/shipping" / name).read_text() for name in ("tls.crt", "tls.key", "ca.crt")})
    for service, port in (("postgres", 5432), ("rabbitmq", 5672), ("kafka", 19092), ("orders", 8444)):
        container = json.loads(command(["docker", "inspect", f"shipping-lab9-{service}-1"]))[0]
        address = container["NetworkSettings"]["Networks"]["shipping-lab9_default"]["IPAddress"]
        apply({"apiVersion": "v1", "kind": "Service", "metadata": metadata(service), "spec": {"ports": [{"name": "service", "port": port, "targetPort": port}]}})
        details = metadata(service + "-docker")
        details["labels"] = {"kubernetes.io/service-name": service, "endpointslice.kubernetes.io/managed-by": "shipping-lab9"}
        apply({"apiVersion": "discovery.k8s.io/v1", "kind": "EndpointSlice", "metadata": details, "addressType": "IPv4", "ports": [{"name": "service", "protocol": "TCP", "port": port}], "endpoints": [{"addresses": [address], "conditions": {"ready": True}}]})
    for filename in ("deployment.yaml", "service.yaml", "relay.yaml", "nginx-hpa.yaml"):
        print(command(KUBECTL + ["-n", NAMESPACE, "apply", "-f", str(ROOT / "k8s" / filename)]).strip())
    print(command(KUBECTL + ["-n", NAMESPACE, "rollout", "status", "deployment/shipping-service", "--timeout=180s"]))
