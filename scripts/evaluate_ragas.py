#!/usr/bin/env python3
"""Génère les réponses puis calcule Faithfulness, Answer Relevance et Context Recall avec Ragas.

python scripts/evaluate_ragas.py --n 5
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.services.rag_engine import HybridRAGEngine, build_context, llm_settings  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=5, help="nombre de questions")
    ap.add_argument("--societe", help="ne garder que cette société (lvmh, orange, totalenergies)")
    args = ap.parse_args()
    base, key, model = llm_settings()

    from langchain_core.embeddings import Embeddings
    from langchain_openai import ChatOpenAI
    from ragas import EvaluationDataset, evaluate
    from ragas.embeddings import LangchainEmbeddingsWrapper
    from ragas.llms import LangchainLLMWrapper
    from ragas.metrics import Faithfulness, LLMContextRecall, ResponseRelevancy
    from ragas.run_config import RunConfig

    engine = HybridRAGEngine()
    golden = [
        g
        for g in json.loads(Path("data/benchmark_golden.json").read_text(encoding="utf-8"))
        if not args.societe or g["societe"] == args.societe
    ][: args.n]
    rows, latencies = [], []
    for item in golden:
        r = engine.answer(item["question"], {"societe": item["societe"]})
        t = r["timings"]
        latencies.append(sum(t[k] for k in ("encodage", "qdrant", "bm25", "rrf", "rerank", "generation")))
        rows.append(
            {
                "user_input": item["question"],
                "response": r["answer"],
                "retrieved_contexts": [build_context(r["final"])],
                "reference": item["ground_truth"],
            }
        )
        print(f"{item['id']} : {r['answer'][:100]}")
    Path("data/processed").mkdir(parents=True, exist_ok=True)
    Path("data/processed/reponses_ragas.json").write_text(
        json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    class LocalEmbeddings(Embeddings):
        def embed_documents(self, texts):
            return engine.embedder.encode(texts, normalize_embeddings=True).tolist()

        def embed_query(self, text):
            return self.embed_documents([text])[0]

    result = evaluate(
        dataset=EvaluationDataset.from_list(rows),
        metrics=[Faithfulness(), ResponseRelevancy(strictness=1), LLMContextRecall()],
        llm=LangchainLLMWrapper(ChatOpenAI(base_url=base, api_key=key, model=model, temperature=0)),
        embeddings=LangchainEmbeddingsWrapper(LocalEmbeddings()),
        run_config=RunConfig(max_workers=1, timeout=180),
    )
    table = result.to_pandas()
    names = [c for c in ("faithfulness", "answer_relevancy", "context_recall") if c in table.columns]
    lines = [
        f"# Résultats Ragas (juge et générateur : {model})",
        "",
        "| ID | Question | " + " | ".join(names) + " | Latence totale (ms) |",
        "| :-: | :-- |" + " :-: |" * (len(names) + 1),
    ]
    for item, (_, row), ms in zip(golden, table.iterrows(), latencies, strict=False):
        lines.append(
            f"| {item['id']} | {item['question']} | " + " | ".join(f"{row[c]:.2f}" for c in names) + f" | {ms:.0f} |"
        )
    lines.append(
        "| | **Moyenne** | "
        + " | ".join(f"{table[c].mean():.2f}" for c in names)
        + f" | {sum(latencies) / len(latencies):.0f} |"
    )
    lines += ["", "Valeurs « nan » : le calcul a échoué pour cette ligne (elles sont exclues de la moyenne)."]
    Path("docs/resultats_ragas.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
