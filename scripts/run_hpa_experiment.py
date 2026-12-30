import argparse
import json
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NAMESPACE = "shipping-lab9"
KUBE = ["kubectl", "--kubeconfig", str(ROOT / ".tools/kubeconfig"), "-n", NAMESPACE]
EVIDENCE = ROOT / "docs/lab9-evidence/shipping"


def command(*arguments, data=None):
    return subprocess.run([*KUBE, *arguments], input=data, capture_output=True, text=True, check=True).stdout.strip()


def apply(document):
    return command("apply", "-f", "-", data=json.dumps(document))


def snapshot(label):
    deployment = json.loads(command("get", "deployment", "shipping-service", "-o", "json"))
    metrics = json.loads(command("get", "--raw", f"/apis/metrics.k8s.io/v1beta1/namespaces/{NAMESPACE}/pods"))
    usages = {}
    for pod in metrics.get("items", []):
        if pod["metadata"]["name"].startswith("shipping-service-"):
            cpu = pod["containers"][0]["usage"]["cpu"]
            value = float(cpu[:-1]) / 1_000_000 if cpu.endswith("n") else float(cpu[:-1]) if cpu.endswith("m") else float(cpu) * 1000
            usages[pod["metadata"]["name"]] = round(value, 2)
    result = {"time": datetime.now(timezone.utc).isoformat(), "phase": label, "desired": deployment["spec"]["replicas"], "ready": deployment["status"].get("readyReplicas", 0), "cpuMillicores": usages, "averagePercent": round(sum(usages.values()) / max(len(usages), 1) / 200 * 100, 1)}
    hpas = json.loads(command("get", "hpa", "-o", "json"))
    if hpas["items"]:
        result["hpa"] = hpas["items"][0].get("status", {})
    print(json.dumps(result), flush=True)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("scenario", choices=["normal", "flash", "calibration"])
    parser.add_argument("--rps", type=float, required=True)
    parser.add_argument("--warmup", type=int, default=60)
    parser.add_argument("--observe", type=int, default=240)
    parser.add_argument("--cooldown", type=int, default=120)
    args = parser.parse_args()
    if args.warmup + args.observe > 900 or args.cooldown > 300:
        parser.error("Experiment exceeds bounded duration")
    command("delete", "hpa", "shipping-hpa", "--ignore-not-found")
    command("scale", "deployment/shipping-service", "--replicas=3")
    command("rollout", "status", "deployment/shipping-service", "--timeout=120s")
    session = json.loads((ROOT / "secrets/test-session.json").read_text())
    apply({"apiVersion": "v1", "kind": "Secret", "metadata": {"name": "lab9-load-token", "namespace": NAMESPACE}, "stringData": {"token": session["accounts"]["admin"]["token"]}})
    apply({"apiVersion": "v1", "kind": "ConfigMap", "metadata": {"name": "lab9-load-script", "namespace": NAMESPACE}, "data": {"load.py": (ROOT / "scripts/hpa_load.py").read_text()}})
    job = "load-" + args.scenario + "-" + str(int(time.time()))
    apply({"apiVersion": "batch/v1", "kind": "Job", "metadata": {"name": job, "namespace": NAMESPACE}, "spec": {"backoffLimit": 0, "activeDeadlineSeconds": args.warmup + args.observe + 60, "template": {"spec": {"restartPolicy": "Never", "containers": [{"name": "load", "image": "imaneibnchakroune9/shipping-service:3.0", "imagePullPolicy": "IfNotPresent", "command": ["python", "/load/load.py", "--rps", str(args.rps), "--seconds", str(args.warmup + args.observe)], "resources": {"requests": {"cpu": "50m", "memory": "128Mi"}, "limits": {"cpu": "1000m", "memory": "256Mi"}}, "volumeMounts": [{"name": "script", "mountPath": "/load"}, {"name": "token", "mountPath": "/credentials", "readOnly": True}]}], "volumes": [{"name": "script", "configMap": {"name": "lab9-load-script"}}, {"name": "token", "secret": {"secretName": "lab9-load-token"}}]}}}})
    command("wait", "--for=condition=Ready", "pod", "-l", "job-name=" + job, "--timeout=90s")
    samples = []
    try:
        for phase, duration in (("warmup-three-replicas", args.warmup), ("autoscaling", args.observe), ("cooldown", args.cooldown)):
            if phase == "autoscaling" and args.scenario != "calibration":
                command("apply", "-f", str(ROOT / "k8s/hpa.yaml"))
            deadline = time.monotonic() + duration
            while time.monotonic() < deadline:
                samples.append(snapshot(phase))
                time.sleep(min(15, max(0, deadline - time.monotonic())))
        print(command("logs", "job/" + job), flush=True)
        print(command("get", "events", "--field-selector", "involvedObject.kind=HorizontalPodAutoscaler", "--sort-by=.lastTimestamp"), flush=True)
    finally:
        EVIDENCE.mkdir(parents=True, exist_ok=True)
        (EVIDENCE / ("hpa-" + args.scenario + ".json")).write_text(json.dumps({"scenario": args.scenario, "rps": args.rps, "samples": samples}, indent=2))
        try:
            (EVIDENCE / ("hpa-" + args.scenario + "-load.txt")).write_text(command("logs", "job/" + job))
            (EVIDENCE / ("hpa-" + args.scenario + "-events.txt")).write_text(command("get", "events", "--field-selector", "involvedObject.kind=HorizontalPodAutoscaler", "--sort-by=.lastTimestamp"))
        except subprocess.CalledProcessError:
            pass
