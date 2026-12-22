#!/usr/bin/env python3
"""Démo S3 : dense seul contre hybride + reranker, avec latences.

  python scripts/rag_hybrid_poc.py                 # interactif (modèles chargés une seule fois)
  python scripts/rag_hybrid_poc.py --pieges        # les 3 requêtes pièges
  python scripts/rag_hybrid_poc.py --query "..." --societe lvmh --generate
Dans le mode interactif : /societe NOM, /reset, /gen (réponse du LLM on/off), /q
"""

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.services.rag_engine import HybridRAGEngine  # noqa: E402

PIEGES = [
    ("Quelle quantité de cuivre est utilisée au-delà des seuils réglementaires ?", "lvmh"),
    ("Dans le cadre de quelle stratégie LIFE 360 les coûts du plan de transition sont-ils estimés ?", "lvmh"),
    ("Quel est l'endettement financier net à la fin de 2024 ?", "orange"),
]


def show(engine, query, filters, args, generate):
    run = engine.answer if generate else engine.search
    result = run(query, filters or None, candidates=args.candidates)
    print(f"\n{'=' * 100}\nQuestion : {query}\nFiltre : {filters or 'aucun'}")
    print(
        "\n| Rang | Dense seul (chunk, page) | Cosine | Après reranker (chunk, page) | Cross-Encoder | Rang dense / BM25 |"
    )
    print("| :-: | :-- | :-: | :-- | :-: | :-: |")
    for i, (d, r) in enumerate(zip(result["dense"][:5], result["final"], strict=False), 1):
        print(
            f"| {i} | {d['chunk_id']} (p. {d['page']}) | {d['score_dense']:.4f} | {r['chunk_id']} (p. {r['page']}) "
            f"| {r['score_cross']:.4f} | {r.get('rang_dense', '-')} / {r.get('rang_sparse', '-')} |"
        )
    for title, hits in (("DENSE SEUL", result["dense"][:3]), ("APRÈS RERANKING", result["final"][:3])):
        print(f"\n--- {title} : extraits ---")
        for i, h in enumerate(hits, 1):
            print(f"[{i}] p. {h['page']} ({h['content_type']}) {' '.join(h['content'].split())[:220]}")
    if generate:
        print(f"\n--- RÉPONSE ---\n{result['answer']}")
    print("\nLatences (ms) : " + " | ".join(f"{k} {v:.0f}" for k, v in result["timings"].items()))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--query")
    ap.add_argument("--pieges", action="store_true")
    ap.add_argument("--societe")
    ap.add_argument("--generate", action="store_true", help="ajoute la réponse du LLM")
    ap.add_argument("--candidates", type=int, default=20, help="candidats par voie et envoyés au reranker")
    args = ap.parse_args()

    t0 = time.perf_counter()
    engine = HybridRAGEngine()
    engine.search("préchauffage", candidates=2)
    print(f"Moteur prêt en {time.perf_counter() - t0:.0f} s ({len(engine.docs)} chunks).")
    filters = {"societe": args.societe} if args.societe else {}

    if args.pieges:
        for query, societe in PIEGES:
            show(engine, query, {"societe": societe}, args, args.generate)
    elif args.query:
        show(engine, args.query, filters, args, args.generate)
    else:
        generate = args.generate
        while True:
            try:
                line = input("\nQuestion> ").strip()
            except (EOFError, KeyboardInterrupt):
                break
            if line == "/q":
                break
            if line.startswith("/societe "):
                filters = {"societe": line.split()[1].lower()}
                print("Filtre :", filters)
            elif line == "/reset":
                filters = {}
                print("Filtre effacé.")
            elif line == "/gen":
                generate = not generate
                print("Réponse LLM :", "activée" if generate else "désactivée")
            elif line.startswith("/"):
                print("Commandes : /societe NOM | /reset | /gen | /q")
            elif line:
                try:
                    show(engine, line, filters, args, generate)
                except Exception as exc:  # ne pas quitter pendant la démo
                    print("Erreur :", exc)


if __name__ == "__main__":
    main()
