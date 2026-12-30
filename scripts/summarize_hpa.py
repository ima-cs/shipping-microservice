import json
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.stdout.reconfigure(encoding="utf-8")
EVIDENCE = ROOT / "docs/lab9-evidence/shipping"
rows = ["# Résultats HPA réellement mesurés", ""]
for name in ("normal", "flash"):
    document = json.loads((EVIDENCE / ("hpa-" + name + ".json")).read_text())
    load = json.loads((EVIDENCE / ("hpa-" + name + "-load.txt")).read_text())
    samples = document["samples"]
    warmup = [sample["averagePercent"] for sample in samples if sample["phase"] == "warmup-three-replicas" and sample["cpuMillicores"]][-3:]
    transitions = []
    for sample in samples:
        if not transitions or transitions[-1] != sample["desired"]:
            transitions.append(sample["desired"])
    first = next(sample for sample in samples if sample["phase"] == "autoscaling")
    changed = next((sample for sample in samples if sample["phase"] == "autoscaling" and sample["desired"] != 3), None)
    elapsed = (datetime.fromisoformat(changed["time"]) - datetime.fromisoformat(first["time"])).total_seconds() if changed else None
    errors = sum(count for status, count in load["statuses"].items() if status != "200")
    rows.extend([f"## {name}", f"Débit demandé : {document['rps']} requêtes/s ; durée réelle de charge : {load['elapsedSeconds']} s.", f"Utilisations CPU des trois derniers relevés initiaux : {warmup} % (request 200m).", f"Réplicas désirés successifs, toutes phases : {' → '.join(map(str, transitions))}.", f"Premier changement observé après activation HPA : {elapsed} s par rapport au premier relevé de la phase automatique (résolution de mesure, pas temps exact du contrôleur).", f"HTTP : {load['statuses']} ; total {load['requests']}, erreurs {errors} ({100 * errors / load['requests']:.2f} %), latence moyenne {load['meanLatencyMs']} ms.", f"Dernier relevé : {samples[-1]['time']}, {samples[-1]['desired']} désiré(s), {samples[-1]['ready']} prêt(s).", ""])
rows.extend(["## Interprétation et limites", "Normal : CPU initial voisin de 20 %, réduction 3 → 1 conforme au calcul. La fenêtre descendante de 60 s explique le délai ; après redistribution, un Pod absorbe davantage de charge.", "Flash : CPU initial proche de 90 % mais mesure HPA au moment de la décision à 100 %, donnant ceil(3 × 100 / 70) = 5, et non 4. Les mesures ultérieures, les démarrages et la redistribution entraînent une descente progressive. Le premier essai a atteint 6 et subi des indisponibilités de métriques ; il est conservé séparément.", "La montée en charge n'a pas été sans erreur : timeouts de transport et réponses NGINX 502 sont comptés, donc aucune disponibilité parfaite n'est revendiquée. Le PC mono-nœud partage CPU, mémoire et stockage avec des applications préexistantes ; ces applications n'ont pas été arrêtées. Les limites de capacité et les interruptions de Metrics Server empêchent d'extrapoler une garantie de production.", "Un relevé brut ayant cpuMillicores={} signifie métrique absente, jamais CPU nul. Le script initial écrivait 0.0 dans ce cas ; les captures et analyses l'affichent N/A, et le script corrigé utilise null. Les JSON bruts restent conservés sans réécriture.", "Le trafic réel est inférieur au débit demandé en saturation : le générateur borne les connexions/tâches et ne crée pas de file d'attente illimitée. Les compteurs enregistrés font foi."])
(EVIDENCE / "hpa-summary.md").write_text("\n\n".join(rows) + "\n", encoding="utf-8")
print("\n".join(rows))
