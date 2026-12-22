# Rapport de tests — FinRAG-Insight

Généré le 22/12/2026 par `python scripts/generate_test_report.py`.

- Résultat pytest : **92 passed in 5.10s**
- Couverture globale (`--cov=app`) : **95.7 %** (seuil exigé : 80 %)
- Tests hermétiques : aucun réseau, aucun modèle chargé, aucune API payante (garde-fou dans `tests/conftest.py`).

## Couverture par module

| Module | Instructions | Manquantes | Couverture |
| :-- | --: | --: | --: |
| `app/api/routes_chat.py` | 27 | 0 | 100 % |
| `app/api/routes_system.py` | 23 | 2 | 91 % |
| `app/core/config.py` | 18 | 1 | 94 % |
| `app/core/database.py` | 11 | 2 | 82 % |
| `app/core/errors.py` | 18 | 0 | 100 % |
| `app/main.py` | 34 | 3 | 91 % |
| `app/models/chat.py` | 23 | 0 | 100 % |
| `app/schemas/chat.py` | 68 | 0 | 100 % |
| `app/services/chat_store.py` | 22 | 0 | 100 % |
| `app/services/health.py` | 23 | 0 | 100 % |
| `app/services/rag_engine.py` | 139 | 13 | 91 % |
| `app/services/rag_service.py` | 28 | 0 | 100 % |
| `app/services/rag_stream.py` | 78 | 1 | 99 % |

## Ce qui est testé

- DTO Pydantic : prompt vide / trop court (422), `top_k` hors 1..20, champs inconnus, filtres.
- Fusion RRF : formule 1/(k+rang), rangs par voie, troncature, cas vides.
- Flux SSE : `text/event-stream`, ordre `status → sources → token → done`, événement `error` normalisé.
- API : `/health` (healthy / degraded), `/history` (pagination, 503), `/sync`, 422 et 500 normalisés.
- Services : persistance (SQLite en mémoire), sondes de santé, chargement unique du moteur, lifespan.
- Jeu d'or : intégrité de `data/benchmark_golden.json`.

## Limites

Les tests ne mesurent pas la qualité des réponses du LLM (non déterministe, payant) : elle relève de `scripts/evaluate_ragas.py` sur le jeu d'or, exécuté à la main et non dans la CI.
