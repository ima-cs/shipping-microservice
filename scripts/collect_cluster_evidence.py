import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "docs/lab9-evidence/shipping"
PREFIX = ["docker", "exec", "shipping-lab9-control-plane", "kubectl", "--kubeconfig=/etc/kubernetes/admin.conf"]


def command(*arguments):
    result = subprocess.run([*PREFIX, *arguments], capture_output=True, text=True, check=True, timeout=60)
    return result.stdout


if __name__ == "__main__":
    transcript = ["Collected UTC: " + datetime.now(timezone.utc).isoformat()]
    for arguments in [("get", "nodes"), ("get", "apiservices", "v1beta1.metrics.k8s.io"), ("-n", "shipping-lab9", "get", "hpa"), ("-n", "shipping-lab9", "get", "deployments"), ("-n", "shipping-lab9", "get", "pods"), ("-n", "shipping-lab9", "top", "pods"), ("-n", "shipping-lab9", "get", "events", "--field-selector", "involvedObject.kind=HorizontalPodAutoscaler", "--sort-by=.lastTimestamp")]:
        transcript.extend(["\n$ kubectl " + " ".join(arguments), command(*arguments)])
    (EVIDENCE / "cluster-final.txt").write_text("\n".join(transcript), encoding="utf-8")
    jobs = json.loads(command("-n", "shipping-lab9", "get", "jobs", "-o", "json"))["items"]
    flash_jobs = sorted((job for job in jobs if job["metadata"]["name"].startswith("load-flash-")), key=lambda job: job["metadata"]["creationTimestamp"])
    if flash_jobs:
        (EVIDENCE / "hpa-flash-initial-load.txt").write_text(command("-n", "shipping-lab9", "logs", "job/" + flash_jobs[0]["metadata"]["name"]), encoding="utf-8")
    for filename, arguments in {
        "hpa-events-raw.json": ("-n", "shipping-lab9", "get", "events", "--field-selector", "involvedObject.kind=HorizontalPodAutoscaler", "-o", "json"),
        "hpa-final-state.json": ("-n", "shipping-lab9", "get", "hpa", "-o", "json"),
    }.items():
        (EVIDENCE / filename).write_text(command(*arguments), encoding="utf-8")
    print("Collected real cluster state, controller events and initial flash load counters")
