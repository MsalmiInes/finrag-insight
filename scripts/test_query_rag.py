#!/usr/bin/env python3
"""Teste query_rag (flux asynchrone) avec les vrais modèles.

  python scripts/test_query_rag.py
  python scripts/test_query_rag.py --question "..." --attendu "51 %"
"""
import argparse
import asyncio
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.services.rag_engine import query_rag  # noqa: E402


async def run(question: str, attendu: str | None) -> int:
    t0 = time.perf_counter()
    first, parts = None, []
    async for token in query_rag(question):
        if first is None:
            first = time.perf_counter() - t0
        parts.append(token)
        print(token, end="", flush=True)
    total = time.perf_counter() - t0
    answer = "".join(parts)
    print(f"\n\nMorceaux reçus : {len(parts)} | premier morceau : {first or 0:.1f} s | total : {total:.1f} s "
          "(chargement des modèles inclus la première fois)")
    ok = bool(parts) and (attendu is None or attendu in answer)
    print("RÉSULTAT :", "OK" if ok else "KO", f"(attendu : {attendu})" if attendu else "")
    return 0 if ok else 1


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--question", default="Quelle part des émissions de GES du scope 3 de LVMH en 2024 "
                                          "provient du groupe d'activités Mode et Maroquinerie ?")
    ap.add_argument("--attendu", default="51")
    args = ap.parse_args()
    sys.exit(asyncio.run(run(args.question, args.attendu)))
