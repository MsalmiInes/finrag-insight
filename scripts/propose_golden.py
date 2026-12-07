#!/usr/bin/env python3
"""Propose des questions de référence pour une société, à VALIDER à la main dans le PDF.

  python scripts/propose_golden.py --societe orange --n 8
Écrit data/golden_candidates.json. Chaque candidat a valide_humainement = false.
Le LLM peut se tromper : relire la réponse dans le PDF (page indiquée) avant de la valider.
"""
import argparse
import json
import random
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.services.rag_engine import llm_settings  # noqa: E402

OUT = Path("data/golden_candidates.json")
PROMPT = """Société : {societe}, document d'enregistrement universel {exercice}, page {page}.
Extrait :
\"\"\"
{content}
\"\"\"
Écris UNE question d'analyste financier dont la réponse est un fait précis écrit dans cet extrait.
La question doit être autonome : cite la société et l'année, sans écrire « l'extrait » ni « ci-dessus ».
Réponds uniquement en JSON : {{"question": "...", "reponse": "...", "preuve": "..."}}
« preuve » = 3 à 12 mots copiés EXACTEMENT de l'extrait, qui contiennent la réponse.
Si l'extrait ne permet pas une bonne question, réponds {{"skip": true}}."""


def squash(text: str) -> str:
    return re.sub(r"[\s|]+", "", text.replace("’", "'")).lower()


def select_chunks(docs: list[dict], n: int, seed: int = 7) -> list[dict]:
    """Chunks avec des chiffres, de taille moyenne, une seule fois par page, tirés au hasard (graine fixe)."""
    ok = [d for d in docs if re.search(r"\d{2}", d["content"]) and 80 <= d.get("token_count", 0) <= 500
          and d["page"] > 5]
    random.Random(seed).shuffle(ok)
    seen, chosen = set(), []
    for d in ok:
        if d["page"] not in seen:
            seen.add(d["page"])
            chosen.append(d)
    return chosen[:n * 3]  # marge : certains seront refusés


def check_candidate(raw: str, chunk: dict) -> dict | None:
    """Retourne le candidat si le JSON est correct ET si la preuve est copiée mot pour mot du chunk."""
    match = re.search(r"\{.*\}", raw, re.S)
    if not match:
        return None
    try:
        data = json.loads(match.group(0))
    except json.JSONDecodeError:
        return None
    if data.get("skip"):
        return None
    question, reponse, preuve = (str(data.get(k, "")).strip() for k in ("question", "reponse", "preuve"))
    if len(question) < 20 or not reponse or len(squash(preuve)) < 4 or squash(preuve) not in squash(chunk["content"]):
        return None
    return {"question": question, "ground_truth": reponse, "societe": chunk["societe"], "page": chunk["page"],
            "preuve": preuve, "ground_truth_contexts": [chunk["chunk_id"]], "valide_humainement": False}


def ask_llm(prompt: str) -> str:
    base, key, model = llm_settings()
    body = {"model": model, "temperature": 0, "messages": [{"role": "user", "content": prompt}]}
    request = urllib.request.Request(f"{base}/chat/completions", data=json.dumps(body).encode(),
                                     headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json",
                                              "User-Agent": "finrag-insight/0.3"})
    for attempt in range(5):  # limite de débit (429) : attendre puis réessayer
        try:
            with urllib.request.urlopen(request, timeout=120) as response:
                return json.load(response)["choices"][0]["message"]["content"] or ""
        except urllib.error.HTTPError as exc:
            if exc.code != 429 or attempt == 4:
                raise
            print(f"  limite atteinte, attente {30 * (attempt + 1)} s...")
            time.sleep(30 * (attempt + 1))
    return ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--societe", required=True, help="orange, totalenergies ou lvmh")
    ap.add_argument("--n", type=int, default=8, help="nombre de candidats souhaités")
    ap.add_argument("--seed", type=int, default=7)
    args = ap.parse_args()

    from qdrant_client import QdrantClient
    from qdrant_client.http import models as qm

    client = QdrantClient("localhost", port=6333, timeout=60)
    flt = qm.Filter(must=[qm.FieldCondition(key="societe", match=qm.MatchValue(value=args.societe))])
    docs, offset = [], None
    while True:
        points, offset = client.scroll("finrag_docs", scroll_filter=flt, limit=256, offset=offset, with_payload=True)
        docs += [dict(p.payload) for p in points]
        if offset is None:
            break
    print(f"{len(docs)} chunks pour {args.societe}.")

    candidates = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else []
    known = {c["ground_truth_contexts"][0] for c in candidates}
    added = 0
    for chunk in select_chunks(docs, args.n, args.seed):
        if added >= args.n:
            break
        if chunk["chunk_id"] in known:
            continue
        prompt = PROMPT.format(societe=args.societe, exercice=chunk.get("exercice"), page=chunk["page"],
                               content=chunk["content"][:3000])
        try:
            item = check_candidate(ask_llm(prompt), chunk)
        except Exception as exc:  # limite de débit, réseau...
            print("Erreur LLM :", exc)
            continue
        if item:
            candidates.append(item)
            added += 1
            print(f"+ p. {item['page']} | {item['question']} -> {item['ground_truth']}")
    OUT.write_text(json.dumps(candidates, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"\n{added} candidats ajoutés dans {OUT}. À valider dans le PDF.")


if __name__ == "__main__":
    main()
