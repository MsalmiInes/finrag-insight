#!/usr/bin/env python3
"""
Benchmark de retrieval : compare plusieurs collections (tailles de chunks) sur des questions de référence.

Pertinence = la page du chunk retourné figure dans `page_reference` (plusieurs pages : "19|20").
Mesures : Recall@5, Recall@10 et MRR. Le modèle est chargé une seule fois ; chaque question est
vectorisée une seule fois puis réutilisée pour toutes les collections.

Exemple :
  python scripts/benchmark_chunking.py --collections finrag_test=512 finrag_test_256=256
"""

from __future__ import annotations

import argparse
import csv
import os
from datetime import date
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()


def read_questions(path: Path) -> list[dict]:
    rows = []
    with path.open(encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            pages = {int(p) for p in str(r["page_reference"]).replace(" ", "").split("|") if p}
            rows.append(
                {
                    "question": r["question"].strip(),
                    "pages": pages,
                    "attendue": (r.get("reponse_attendue") or "").strip(),
                }
            )
    return rows


def first_hit_rank(ranked_pages: list[int], relevant: set[int]) -> int | None:
    """Rang (1-indexé) du premier résultat dont la page est pertinente, sinon None."""
    for i, page in enumerate(ranked_pages, 1):
        if page in relevant:
            return i
    return None


def metrics(ranks: list[int | None]) -> dict:
    n = len(ranks)

    def rec(k):
        return sum(1 for r in ranks if r is not None and r <= k) / n

    mrr = sum(1 / r for r in ranks if r) / n
    return {"recall5": rec(5), "recall10": rec(10), "mrr": mrr}


def main():
    ap = argparse.ArgumentParser(description="Benchmark de chunking (Recall@k, MRR)")
    ap.add_argument("--questions", default="data/eval/questions_echantillon.csv")
    ap.add_argument("--collections", nargs="+", required=True, help="nom=étiquette, ex. finrag_test=512")
    ap.add_argument("--top-k", type=int, default=10)
    ap.add_argument("--model", default=os.getenv("EMBEDDING_MODEL_NAME", "BAAI/bge-m3"))
    ap.add_argument("--out", default="docs/benchmark_chunking_s2.md")
    args = ap.parse_args()

    questions = read_questions(Path(args.questions))
    if not questions:
        raise SystemExit("Aucune question dans le fichier.")

    from qdrant_client import QdrantClient
    from sentence_transformers import SentenceTransformer

    embedder = SentenceTransformer(args.model)
    vectors = embedder.encode(
        [q["question"] for q in questions], normalize_embeddings=True, batch_size=4, show_progress_bar=False
    )
    client = QdrantClient(host=os.getenv("QDRANT_HOST", "localhost"), port=int(os.getenv("QDRANT_REST_PORT", 6333)))

    results = {}
    for spec in args.collections:
        name, _, label = spec.partition("=")
        label = label or name
        ranks, tops = [], []
        for q, vec in zip(questions, vectors, strict=False):
            pts = client.query_points(
                collection_name=name, query=vec.tolist(), limit=args.top_k, with_payload=True
            ).points
            pages = [int((p.payload or {}).get("page", -1)) for p in pts]
            ranks.append(first_hit_rank(pages, q["pages"]))
            tops.append(pages[0] if pages else None)
        results[label] = {
            "collection": name,
            "n_chunks": client.count(name, exact=True).count,
            "ranks": ranks,
            "tops": tops,
            **metrics(ranks),
        }

    labels = list(results)
    lines = [
        f"# Benchmark de chunking (Séance 2), {date.today().isoformat()}",
        "",
        f"Questions : {len(questions)} | Modèle : {args.model} | Top-k : {args.top_k} | "
        "Pertinence = bonne page (proxy au niveau page).",
        "",
        "| Taille de chunk (texte) | Collection | Chunks | Recall@5 | Recall@10 | MRR |",
        "| :-: | :-- | :-: | :-: | :-: | :-: |",
    ]
    for lb in labels:
        r = results[lb]
        lines.append(
            f"| {lb} | {r['collection']} | {r['n_chunks']} | {r['recall5']:.0%} | "
            f"{r['recall10']:.0%} | {r['mrr']:.3f} |"
        )
    lines += [
        "",
        "## Détail par question (rang du premier chunk de la bonne page ; `-` = absent du Top-" + f"{args.top_k})",
        "",
        "| # | Question | Page réf. | " + " | ".join(f"Rang {lb}" for lb in labels) + " |",
        "| :-: | :-- | :-: | " + " | ".join(":-:" for _ in labels) + " |",
    ]
    for i, q in enumerate(questions):
        cells = [str(results[lb]["ranks"][i] or "-") for lb in labels]
        pages = "|".join(str(p) for p in sorted(q["pages"]))
        lines.append(f"| {i + 1} | {q['question'][:90]} | {pages} | " + " | ".join(cells) + " |")
    lines += [
        "",
        "## Limites",
        "",
        f"- Avec {len(questions)} questions, une seule question pèse {1 / len(questions):.0%} de Recall : "
        "les écarts de quelques points ne sont pas statistiquement significatifs.",
        "- Seuls les chunks de **texte** changent de taille ; les tableaux gardent leur taille (jusqu'à 1 024 tokens) dans toutes les collections.",
        "- Pertinence mesurée au niveau de la page : un chunk de la bonne page peut ne pas contenir la réponse exacte.",
        "- Échantillon de 31 pages d'un seul document : à refaire sur le corpus complet avec le Golden Dataset en S3.",
    ]
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    print(f"\nRapport écrit dans {out}")


if __name__ == "__main__":
    main()
