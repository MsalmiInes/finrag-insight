"""Génère docs/rapport_tests.md : lance pytest avec couverture et écrit le rapport (valeurs réelles, pas recopiées)."""

import json
import subprocess
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    cmd = [sys.executable, "-m", "pytest", "-q", "--cov=app", "--cov-report=json:coverage.json", "--durations=0"]
    run = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    summary = next((ln for ln in reversed(run.stdout.splitlines()) if " passed" in ln or " failed" in ln), "?")
    cov = json.loads((ROOT / "coverage.json").read_text())
    rows = ["| Module | Instructions | Manquantes | Couverture |", "| :-- | --: | --: | --: |"]
    for name, data in sorted(cov["files"].items()):
        s = data["summary"]
        if s["num_statements"]:
            rows.append(f"| `{name}` | {s['num_statements']} | {s['missing_lines']} | {s['percent_covered']:.0f} % |")
    total = cov["totals"]["percent_covered"]
    lines = [
        "# Rapport de tests — FinRAG-Insight",
        "",
        f"Généré le {date.today():%d/%m/%Y} par `python scripts/generate_test_report.py`.",
        "",
        f"- Résultat pytest : **{summary}**",
        f"- Couverture globale (`--cov=app`) : **{total:.1f} %** (seuil exigé : 80 %)",
        "- Tests hermétiques : aucun réseau, aucun modèle chargé, aucune API payante (garde-fou dans `tests/conftest.py`).",
        "",
        "## Couverture par module",
        "",
        *rows,
        "",
        "## Ce qui est testé",
        "",
        "- DTO Pydantic : prompt vide / trop court (422), `top_k` hors 1..20, champs inconnus, filtres.",
        "- Fusion RRF : formule 1/(k+rang), rangs par voie, troncature, cas vides.",
        "- Flux SSE : `text/event-stream`, ordre `status → sources → token → done`, événement `error` normalisé.",
        "- API : `/health` (healthy / degraded), `/history` (pagination, 503), `/sync`, 422 et 500 normalisés.",
        "- Services : persistance (SQLite en mémoire), sondes de santé, chargement unique du moteur, lifespan.",
        "- Jeu d'or : intégrité de `data/benchmark_golden.json`.",
        "",
        "## Limites",
        "",
        "Les tests ne mesurent pas la qualité des réponses du LLM (non déterministe, payant) : elle relève de "
        "`scripts/evaluate_ragas.py` sur le jeu d'or, exécuté à la main et non dans la CI.",
    ]
    (ROOT / "docs" / "rapport_tests.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"docs/rapport_tests.md écrit — {summary} — couverture {total:.1f} %")
    return run.returncode


if __name__ == "__main__":
    raise SystemExit(main())
