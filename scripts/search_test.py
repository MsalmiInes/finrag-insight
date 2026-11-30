#!/usr/bin/env python3
"""
Test de recherche sémantique Top-k avec filtre par métadonnées (Séance 2, démo H3).

Exemples :
  python scripts/search_test.py --query "Quelle est la consommation totale d'énergie en 2024 ?"
  python scripts/search_test.py --query "consommation d'énergie" --societe lvmh --exercice 2024 --type table
  python scripts/search_test.py --query "endettement net" --top-k 5 --collection finrag_docs
"""
from __future__ import annotations

import argparse
import os
import time

from dotenv import load_dotenv

load_dotenv()


def build_filter(args):
    from qdrant_client.http import models as qm

    must = []
    if args.societe:
        must.append(qm.FieldCondition(key="societe", match=qm.MatchValue(value=args.societe.lower())))
    if args.exercice:
        must.append(qm.FieldCondition(key="exercice", match=qm.MatchValue(value=args.exercice)))
    if args.page:
        must.append(qm.FieldCondition(key="page", match=qm.MatchValue(value=args.page)))
    if args.type:
        must.append(qm.FieldCondition(key="content_type", match=qm.MatchValue(value=args.type)))
    return qm.Filter(must=must) if must else None


def main():
    ap = argparse.ArgumentParser(description="Recherche sémantique Top-k dans Qdrant")
    ap.add_argument("--query", required=True, help="question en langage naturel")
    ap.add_argument("--top-k", type=int, default=5)
    ap.add_argument("--collection", default=os.getenv("QDRANT_COLLECTION_NAME", "finrag_docs"))
    ap.add_argument("--model", default=os.getenv("EMBEDDING_MODEL_NAME", "BAAI/bge-m3"))
    ap.add_argument("--societe", help="filtre : lvmh, orange, totalenergies...")
    ap.add_argument("--exercice", type=int, help="filtre : 2024")
    ap.add_argument("--page", type=int, help="filtre : numéro de page du PDF")
    ap.add_argument("--type", choices=["text", "table"], help="filtre : type de chunk")
    ap.add_argument("--chars", type=int, default=300, help="longueur de l'extrait affiché")
    args = ap.parse_args()

    from qdrant_client import QdrantClient
    from sentence_transformers import SentenceTransformer

    t0 = time.perf_counter()
    embedder = SentenceTransformer(args.model)
    t_load = time.perf_counter() - t0

    client = QdrantClient(host=os.getenv("QDRANT_HOST", "localhost"),
                          port=int(os.getenv("QDRANT_REST_PORT", 6333)))
    flt = build_filter(args)

    t1 = time.perf_counter()
    vector = embedder.encode(args.query, normalize_embeddings=True).tolist()
    t_embed = time.perf_counter() - t1

    t2 = time.perf_counter()
    points = client.query_points(collection_name=args.collection, query=vector, query_filter=flt,
                                 limit=args.top_k, with_payload=True).points
    t_search = time.perf_counter() - t2

    line = "=" * 88
    print(f"\n{line}\nQuestion   : {args.query}")
    print(f"Collection : {args.collection} | Top-{args.top_k} | Distance : Cosine")
    filtres = {k: v for k, v in {"societe": args.societe, "exercice": args.exercice,
                                 "page": args.page, "type": args.type}.items() if v}
    print(f"Filtre     : {filtres or 'aucun'}")
    print(f"Temps      : embedding {t_embed * 1000:.0f} ms | recherche Qdrant {t_search * 1000:.0f} ms "
          f"(chargement modèle {t_load:.1f} s, hors requête)\n{line}")

    if not points:
        print("Aucun résultat (collection vide ou filtre trop restrictif).")
    for rank, pt in enumerate(points, 1):
        p = pt.payload or {}
        extrait = " ".join(str(p.get("content", "")).split())[:args.chars]
        print(f"\n[Rang {rank}] Score : {pt.score:.4f} | {p.get('societe')} {p.get('exercice')} | "
              f"{p.get('source')} | page {p.get('page')} | {p.get('content_type')}")
        print(f"   {extrait}...")
    print(f"\n{line}\n")


if __name__ == "__main__":
    main()
