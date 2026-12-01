#!/usr/bin/env python3
"""
Test de recherche sémantique Top-k avec filtre par métadonnées (Séance 2, démo H3).

Mode simple (une question) :
  python scripts/search_test.py --query "Quelle est la consommation totale d'énergie ?"
  python scripts/search_test.py --query "consommation d'énergie" --societe lvmh --exercice 2024 --type table

Mode interactif (modèle chargé UNE fois, puis questions à la suite) :
  python scripts/search_test.py --interactive
  Commandes : /societe orange  /exercice 2024  /page 12  /type table  /k 3  /reset  /filtres  /aide  /q
"""
from __future__ import annotations

import argparse
import os
import time

from dotenv import load_dotenv

load_dotenv()

HELP = ("Commandes : /societe NOM | /exercice AAAA | /page N | /type text|table | /k N | "
        "/reset | /filtres | /aide | /q\n(une commande sans valeur efface le filtre correspondant)")


def build_filter(f: dict):
    from qdrant_client.http import models as qm

    must = []
    if f.get("societe"):
        must.append(qm.FieldCondition(key="societe", match=qm.MatchValue(value=str(f["societe"]).lower())))
    if f.get("exercice"):
        must.append(qm.FieldCondition(key="exercice", match=qm.MatchValue(value=int(f["exercice"]))))
    if f.get("page"):
        must.append(qm.FieldCondition(key="page", match=qm.MatchValue(value=int(f["page"]))))
    if f.get("type"):
        must.append(qm.FieldCondition(key="content_type", match=qm.MatchValue(value=f["type"])))
    return qm.Filter(must=must) if must else None


def run_query(client, embedder, collection: str, query: str, filters: dict, top_k: int):
    t1 = time.perf_counter()
    vector = embedder.encode(query, normalize_embeddings=True).tolist()
    t_embed = time.perf_counter() - t1
    t2 = time.perf_counter()
    points = client.query_points(collection_name=collection, query=vector, query_filter=build_filter(filters),
                                 limit=top_k, with_payload=True).points
    return points, t_embed, time.perf_counter() - t2


def print_results(query, collection, top_k, filters, points, t_embed, t_search, chars, t_load=None):
    line = "=" * 88
    shown = {k: v for k, v in filters.items() if v}
    print(f"\n{line}\nQuestion   : {query}")
    print(f"Collection : {collection} | Top-{top_k} | Distance : Cosine")
    print(f"Filtre     : {shown or 'aucun'}")
    extra = f" (chargement modèle {t_load:.1f} s, hors requête)" if t_load is not None else ""
    print(f"Temps      : embedding {t_embed * 1000:.0f} ms | recherche Qdrant {t_search * 1000:.0f} ms{extra}\n{line}")
    if not points:
        print("Aucun résultat (collection vide ou filtre trop restrictif).")
    for rank, pt in enumerate(points, 1):
        p = pt.payload or {}
        extrait = " ".join(str(p.get("content", "")).split())[:chars]
        print(f"\n[Rang {rank}] Score : {pt.score:.4f} | {p.get('societe')} {p.get('exercice')} | "
              f"{p.get('source')} | page {p.get('page')} | {p.get('content_type')}")
        print(f"   {extrait}...")
    print(f"\n{line}\n")


def apply_command(line: str, filters: dict, state: dict) -> str | None:
    """Applique une commande /xxx. Retourne 'quit' pour quitter, sinon None."""
    parts = line[1:].split(maxsplit=1)
    cmd = parts[0].lower() if parts else ""
    val = parts[1].strip() if len(parts) > 1 else ""
    if cmd in ("q", "quit", "exit"):
        return "quit"
    if cmd == "reset":
        filters.update(societe=None, exercice=None, page=None, type=None)
        print("Filtres effacés.")
    elif cmd == "filtres":
        print("Filtres actifs :", {k: v for k, v in filters.items() if v} or "aucun", "| k =", state["k"])
    elif cmd == "societe":
        filters["societe"] = val.lower() or None
        print("Filtre société :", filters["societe"] or "aucun")
    elif cmd in ("exercice", "page", "k"):
        if val and not val.isdigit():
            print(f"/{cmd} attend un nombre.")
            return None
        if cmd == "k":
            state["k"] = int(val) if val else 5
            print("Top-k =", state["k"])
        else:
            filters[cmd] = int(val) if val else None
            print(f"Filtre {cmd} :", filters[cmd] or "aucun")
    elif cmd == "type":
        if val and val not in ("text", "table"):
            print("/type attend text ou table.")
            return None
        filters["type"] = val or None
        print("Filtre type :", filters["type"] or "aucun")
    else:
        print(HELP)
    return None


def interactive(client, embedder, args, t_load: float):
    t = time.perf_counter()
    embedder.encode("préchauffage", normalize_embeddings=True)
    print(f"Modèle prêt (chargement {t_load:.1f} s, préchauffage {time.perf_counter() - t:.1f} s). "
          f"Collection : {args.collection}\n{HELP}")
    filters = {"societe": args.societe, "exercice": args.exercice, "page": args.page, "type": args.type}
    state = {"k": args.top_k}
    while True:
        try:
            line = input("\nQuestion> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not line:
            continue
        if line.startswith("/"):
            if apply_command(line, filters, state) == "quit":
                break
            continue
        points, t_embed, t_search = run_query(client, embedder, args.collection, line, filters, state["k"])
        print_results(line, args.collection, state["k"], filters, points, t_embed, t_search, args.chars)


def main():
    ap = argparse.ArgumentParser(description="Recherche sémantique Top-k dans Qdrant")
    ap.add_argument("--query", help="question en langage naturel (obligatoire hors mode interactif)")
    ap.add_argument("--interactive", action="store_true", help="charge le modèle une fois, puis enchaîne les questions")
    ap.add_argument("--top-k", type=int, default=5)
    ap.add_argument("--collection", default=os.getenv("QDRANT_COLLECTION_NAME", "finrag_docs"))
    ap.add_argument("--model", default=os.getenv("EMBEDDING_MODEL_NAME", "BAAI/bge-m3"))
    ap.add_argument("--societe", help="filtre : lvmh, orange, totalenergies...")
    ap.add_argument("--exercice", type=int, help="filtre : 2024")
    ap.add_argument("--page", type=int, help="filtre : numéro de page du PDF")
    ap.add_argument("--type", choices=["text", "table"], help="filtre : type de chunk")
    ap.add_argument("--chars", type=int, default=300, help="longueur de l'extrait affiché")
    args = ap.parse_args()
    if not args.query and not args.interactive:
        ap.error("--query est obligatoire sauf avec --interactive")

    from qdrant_client import QdrantClient
    from sentence_transformers import SentenceTransformer

    t0 = time.perf_counter()
    embedder = SentenceTransformer(args.model)
    t_load = time.perf_counter() - t0
    client = QdrantClient(host=os.getenv("QDRANT_HOST", "localhost"),
                          port=int(os.getenv("QDRANT_REST_PORT", 6333)))

    if args.interactive:
        interactive(client, embedder, args, t_load)
        return
    filters = {"societe": args.societe, "exercice": args.exercice, "page": args.page, "type": args.type}
    points, t_embed, t_search = run_query(client, embedder, args.collection, args.query, filters, args.top_k)
    print_results(args.query, args.collection, args.top_k, filters, points, t_embed, t_search, args.chars, t_load)


if __name__ == "__main__":
    main()
