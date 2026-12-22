#!/usr/bin/env python3
"""Relecture guidée des candidats de data/golden_candidates.json.

Pour chaque candidat : ouvre le PDF à la page indiquée, vérifie la réponse, puis choisis :
  o = valider | n = supprimer | e = corriger la question ou la réponse | s = passer | q = quitter
Le fichier est enregistré après chaque choix.
"""

import json
from pathlib import Path

PATH = Path("data/golden_candidates.json")


def main():
    items = json.loads(PATH.read_text(encoding="utf-8"))
    todo = [c for c in items if not c.get("valide_humainement")]
    print(f"{len(todo)} candidats à relire.\n")
    for n, c in enumerate(todo, 1):
        print("=" * 80)
        print(f"[{n}/{len(todo)}] {c['societe']} | PDF page {c['page']}")
        print("Question :", c["question"])
        print("Réponse  :", c["ground_truth"])
        print("Preuve   :", c["preuve"])
        while True:
            choice = input("Valider ? (o/n/e/s/q) > ").strip().lower()
            if choice in ("o", "n", "e", "s", "q"):
                break
        if choice == "q":
            break
        if choice == "e":
            c["question"] = input("Nouvelle question (Entrée = inchangée) > ").strip() or c["question"]
            c["ground_truth"] = input("Nouvelle réponse (Entrée = inchangée) > ").strip() or c["ground_truth"]
            choice = "o" if input("Valider maintenant ? (o/n) > ").strip().lower() == "o" else "s"
        if choice == "o":
            c["valide_humainement"] = True
        elif choice == "n":
            items.remove(c)
        PATH.write_text(json.dumps(items, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    ok = sum(1 for c in items if c.get("valide_humainement"))
    print(f"\n{ok} validés, {len(items) - ok} en attente. Étape suivante : python scripts/merge_golden.py")


if __name__ == "__main__":
    main()
