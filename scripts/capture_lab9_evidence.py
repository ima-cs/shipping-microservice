import html
import json
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "docs/lab9-evidence/shipping"


def document(title, content):
    return "<!doctype html><html lang='fr'><meta charset='utf-8'><title>" + html.escape(title) + "</title><style>body{font:20px Arial;padding:32px;background:#f2f5fa;color:#18263d;max-width:1200px;margin:auto}h1{font-size:30px;color:#153d70}p{line-height:1.4}pre{background:white;border:1px solid #bbc9dc;border-radius:8px;padding:20px;white-space:pre-wrap;font:20px Consolas;line-height:1.4}</style><h1>" + html.escape(title) + "</h1><p>Imane Ibnchakroune — Shipping LAB 9<br>Visualiseur des transcriptions réelles enregistrées ; aucune reconstitution d'un terminal.</p><pre>" + html.escape(content) + "</pre></html>"


if __name__ == "__main__":
    views = {}
    lines = (EVIDENCE / "jwt-mtls-http.txt").read_text(encoding="utf-8").splitlines()
    views["jwt"] = ("JWT : tests HTTP directs et via Gateway", "\n".join(line for line in lines if "JWT" in line or "ownership" in line or "Auth" in line))
    views["mtls"] = ("mTLS, RabbitMQ, Kafka et persistance", "\n".join(line for line in lines if "mTLS" in line or "RabbitMQ" in line or "Kafka" in line or "persistence" in line))
    for scenario in ("normal", "flash"):
        source = EVIDENCE / ("hpa-" + scenario + ".json")
        if source.exists():
            evidence = json.loads(source.read_text())
            rows = ["UTC                         phase                        Pods  CPU moyen"]
            samples = evidence["samples"]
            selected = [sample for index, sample in enumerate(samples) if index % 3 == 0 or index == len(samples) - 1 or (index and sample['desired'] != samples[index - 1]['desired'])]
            rows.append("Échantillons sélectionnés ; toutes les mesures figurent dans le JSON.")
            for sample in selected:
                metric = f"{sample['averagePercent']:.1f} %" if sample['cpuMillicores'] else "N/A (absence métrique)"
                rows.append(f"{sample['time'][:19]}   {sample['phase']:28} {sample['desired']:>2}   {metric}")
            load = (EVIDENCE / ("hpa-" + scenario + "-load.txt")).read_text()
            events = (EVIDENCE / ("hpa-" + scenario + "-events.txt")).read_text()
            views["hpa-" + scenario] = ("HPA — " + scenario + " — mesures réelles", "\n".join(rows) + "\n\nCharge HTTP :\n" + load + "\n\nÉvénements Kubernetes :\n" + events)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True, timeout=60000)
        page = browser.new_page(viewport={"width": 1280, "height": 1000}, device_scale_factor=1)
        for name, (title, content) in views.items():
            source = EVIDENCE / (name + ".html")
            source.write_text(document(title, content), encoding="utf-8")
            page.goto(source.as_uri())
            page.screenshot(path=str(EVIDENCE / (name + ".png")), full_page=True)
            print("Captured actual evidence viewer:", name)
        browser.close()
