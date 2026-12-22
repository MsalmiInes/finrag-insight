# FinRAG-Insight

Moteur RAG hybride pour analystes financiers : interrogation en langage naturel de documents d'enregistrement universels (DEU) du CAC 40, avec réponses en streaming et citations de pages.

## Problème métier

Un analyste buy-side doit parcourir des rapports de 300 à 700 pages pour retrouver endettement net, engagements hors-bilan et risques. Ctrl+F échoue face aux synonymes financiers (« dette nette », « endettement financier net ») et aux tableaux multi-lignes. FinRAG-Insight extrait, synthétise et cite la page source.

## Architecture

```mermaid
flowchart LR
  U["Client Web<br/>(React / Next.js)"] -- "SSE" --> API["FastAPI<br/>(async + Pydantic v2)"]
  API --> EMB["Embeddings<br/>BAAI/bge-m3 + BM25"]
  EMB --> QD[("Qdrant<br/>dense + sparse, HNSW")]
  QD -- "Top-20 (RRF)" --> RR["Cross-Encoder<br/>bge-reranker-base"]
  RR -- "Top-5" --> LLM["LLM (API)"]
  LLM -- "tokens + citations" --> API
  API --> PG[("PostgreSQL 16<br/>historique")]
  API -.-> TR["Tracing<br/>Langfuse / OTel"]
```

**Pipeline d'ingestion (hors ligne) :** PDF -> extraction par page -> chunking récursif borné par page (512 tokens, overlap 64, tableaux reconstruits et conservés entiers) -> embeddings -> indexation Qdrant.

## Choix techniques

| Composant | Choix | Justification |
| :--- | :--- | :--- |
| Base vectorielle | Qdrant | Hybride dense + sparse natif, filtrage par société / exercice, HNSW |
| Embeddings | BAAI/bge-m3 (1024 dim) | Multilingue, bon en français |
| Reranker | BAAI/bge-reranker-base | Cross-Encoder : lit question et passage ensemble |
| Backend | FastAPI + Pydantic v2 | Asynchrone, validation stricte |
| Streaming | SSE | Réponse mot par mot, latence perçue réduite |

## Métriques cibles

Mesurées sur un Golden Dataset de 30 à 50 questions.

| Métrique | Cible |
| :--- | :-: |
| Recall@5 (après reranking) | >= 80 % |
| Faithfulness (Ragas) | >= 0.85 |
| Answer Relevance (Ragas) | >= 0.80 |
| Latence premier token | < 800 ms |

## Équipe

| Membre | Rôle |
| :--- | :--- |
| Msalmi Ines | Lead Data / Retrieval |
| Chiheb Aouadi | Lead Backend / MLOps |
| Semah Yakoubi | Lead Frontend / Infra |

## Structure du dépôt

```
data/raw/        corpus (PDF non versionnés, voir data/raw/README.md)
docs/            fiche de cadrage, backlog MoSCoW
src/             ingestion, retrieval, api
tests/           tests Pytest
docker-compose.yml   Qdrant + PostgreSQL
```

## Démarrage rapide

```bash
python3 -m venv .venv && source .venv/bin/activate
cp -n .env.example .env   # -n : ne remplace jamais un .env existant ; puis renseigner POSTGRES_PASSWORD
docker compose up -d
curl http://localhost:6333/healthz
```

Dashboard Qdrant : http://localhost:6333/dashboard

## Documentation

- [Fiche de cadrage](docs/fiche_cadrage_projet.md)
- [Backlog MoSCoW](docs/matrice_moscow_backlog.md)
- [Sources du corpus](data/raw/README.md)
## Qualité & CI (Séance 6)

![CI](https://github.com/MsalmiInes/finrag-insight/actions/workflows/ci.yml/badge.svg)

```bash
source .venv/bin/activate
pip install -r requirements-dev.txt
pytest -v                      # 92 tests, < 3 s, sans réseau ni API payante
pytest --cov=app --cov-fail-under=80
ruff check . && ruff format --check .
mypy app
python scripts/generate_test_report.py   # régénère docs/rapport_tests.md
```

Rapport de tests et couverture : [docs/rapport_tests.md](docs/rapport_tests.md).
