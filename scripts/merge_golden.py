#!/usr/bin/env python3
"""Ajoute à data/benchmark_golden.json les candidats que tu as validés (valide_humainement = true)."""

import json
from pathlib import Path

GOLD, CAND = Path("data/benchmark_golden.json"), Path("data/golden_candidates.json")


def merge(gold: list[dict], candidates: list[dict]) -> tuple[list[dict], list[dict]]:
    """Retourne (golden mis à jour, candidats restants). Ignore les doublons de question."""
    questions = {g["question"].strip().lower() for g in gold}
    number = max((int(g["id"][1:]) for g in gold), default=0)
    rest = []
    for c in candidates:
        if not c.get("valide_humainement"):
            rest.append(c)
            continue
        if c["question"].strip().lower() in questions:
            continue
        number += 1
        gold.append(
            {
                "id": f"Q{number}",
                "question": c["question"],
                "ground_truth": c["ground_truth"],
                "societe": c["societe"],
                "page": c["page"],
                "preuve": c["preuve"],
                "ground_truth_contexts": c["ground_truth_contexts"],
                "valide_humainement": True,
            }
        )
        questions.add(c["question"].strip().lower())
    return gold, rest


def main():
    gold = json.loads(GOLD.read_text(encoding="utf-8"))
    cands = json.loads(CAND.read_text(encoding="utf-8"))
    before = len(gold)
    gold, rest = merge(gold, cands)
    GOLD.write_text(json.dumps(gold, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    CAND.write_text(json.dumps(rest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    par = {}
    for g in gold:
        par[g["societe"]] = par.get(g["societe"], 0) + 1
    print(f"{len(gold) - before} questions ajoutées ; total {len(gold)} : {par} ; {len(rest)} candidats restants.")


if __name__ == "__main__":
    main()
