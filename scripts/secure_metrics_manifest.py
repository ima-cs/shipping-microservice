import base64
from pathlib import Path

import yaml

documents = list(yaml.safe_load_all(Path(".tools/metrics-server.yaml").read_text()))
for document in documents:
    if document and document.get("kind") == "APIService":
        document["spec"]["insecureSkipTLSVerify"] = False
        document["spec"]["caBundle"] = base64.b64encode(Path("secrets/metrics/metrics-server.kube-system.svc/ca.crt").read_bytes()).decode()
Path(".tools/metrics-secure.yaml").write_text(yaml.safe_dump_all(documents))
