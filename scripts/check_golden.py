#!/usr/bin/env python3
"""Retrouve dans finrag_docs les chunks qui contiennent chaque preuve du golden dataset (sans modèle)."""

import json
import re
import sys
from pathlib import Path

from qdrant_client import QdrantClient

PATH = Path("data/benchmark_golden.json")


def squash(text: str) -> str:
    return re.sub(r"[\s|]+", "", text.replace("’", "'")).lower()


def main():
    client = QdrantClient("localhost", port=6333, timeout=60)
    docs, offset = [], None
    while True:
        points, offset = client.scroll("finrag_docs", limit=256, offset=offset, with_payload=True)
        docs += [p.payload for p in points]
        if offset is None:
            break
    data = json.loads(PATH.read_text(encoding="utf-8"))
    missing = 0
    for item in data:
        expected = item["page"] if "page" in item else item["page_echantillon"] + 99  # échantillon = pages 100 à 130
        hits = [
            d
            for d in docs
            if d["societe"] == item["societe"]
            and abs(d["page"] - expected) <= 1
            and squash(item["preuve"]) in squash(d["content"])
        ]
        item["ground_truth_contexts"] = [d["chunk_id"] for d in hits]
        item["pages"] = sorted({d["page"] for d in hits})
        missing += not hits
        print(f"{item['id']:>4} {'OK ' if hits else 'KO '} pages {item['pages']} | {item['question'][:70]}")
    PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"\n{len(data) - missing}/{len(data)} preuves retrouvées. Vérifier chaque réponse dans le PDF.")
    sys.exit(1 if missing else 0)


if __name__ == "__main__":
    main()
