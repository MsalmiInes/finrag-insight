# API FinRAG-Insight (séance 4)

API FastAPI asynchrone devant le moteur RAG de la séance 3 : recherche hybride (dense + BM25 + RRF),
reranking Cross-Encoder, réponse du LLM en streaming SSE, historique dans PostgreSQL.

## Lancer

```bash
cd ~/projects/mon-projet-rag && source .venv/bin/activate
pip install -r requirements.txt          # fastapi, uvicorn, sqlalchemy, asyncpg, sse-starlette, httpx
docker compose up -d                     # Qdrant + PostgreSQL
uvicorn app.main:app --reload --port 8000
```

Le serveur répond tout de suite ; le moteur RAG se charge en tâche de fond (environ 1 minute).
`GET /health` passe de `degraded` à `healthy` quand `rag_engine` est prêt. Swagger : http://localhost:8000/docs

## Contrat

| Méthode | Endpoint | Rôle |
|---|---|---|
| GET | `/health` | Disponibilité de PostgreSQL, Qdrant et du moteur RAG |
| POST | `/api/v1/chat/stream` | Streaming SSE : `status`, `sources`, `token`..., `done` (ou `error`) |
| POST | `/api/v1/chat/sync` | Réponse complète, pour les évaluations |
| GET | `/api/v1/history?limit=10&offset=0` | Messages enregistrés, les plus récents d'abord |

Requête : `{"prompt": "...", "session_id": "demo-1", "top_k": 5, "filters": {"societe": "lvmh"}}`.
Les champs inconnus, une question de moins de 3 caractères, `top_k` hors 1 à 20 ou un filtre non autorisé
donnent un HTTP 422 normalisé : `{"error": "validation_error", "detail": [...]}`.

## Flash-Audit (4 minutes)

1. **Architecture.** `app/api` (routes), `app/schemas` (DTOs Pydantic v2), `app/services/rag_stream.py`
   (orchestration), `app/models` + `app/core/database.py` (SQLAlchemy 2.0, asyncpg).
2. **Swagger.** Ouvrir `/docs`, envoyer une question valide, puis `{"prompt": ""}` : rejet 422.
3. **Streaming en direct.**
   ```bash
   curl -N -X POST http://localhost:8000/api/v1/chat/stream -H "Content-Type: application/json" \
     -d '{"prompt": "Quelle part des émissions de GES du scope 3 de LVMH provient de la Mode et Maroquinerie ?", "session_id": "audit-1", "filters": {"societe": "lvmh"}}'
   ```
   Les événements `status` arrivent tout de suite ; environ 30 s de reranking ; puis `sources` et les `token`.
4. **Persistance.**
   ```bash
   docker exec -it finrag-postgres psql -U postgres -d finrag \
     -c "SELECT role, left(content, 60) AS contenu, latency_ms FROM chat_messages ORDER BY created_at DESC LIMIT 4;"
   ```
   (utilisateur et base selon `POSTGRES_USER` et `POSTGRES_DB` dans `.env`).

## Réponses prêtes pour le Q&A

- **Pourquoi asynchrone ?** Un serveur synchrone bloque son worker pendant tout l'appel : 10 utilisateurs
  simultanés saturent le service. Ici la boucle asyncio reste libre : le moteur synchrone de la séance 3 tourne
  dans des threads (`asyncio.to_thread`, `run_in_executor`).
- **Pourquoi SSE et pas WebSocket ?** Le flux est unidirectionnel (serveur vers client), en HTTP standard,
  reconnexion gérée par le navigateur, traverse les proxys.
- **Annulation côté client.** Si le client coupe, la tâche du générateur est annulée par Starlette ; l'échange
  n'est alors pas enregistré (on ne persiste qu'une réponse terminée). Le thread de reranking déjà lancé va
  jusqu'au bout : limite connue.
- **Backpressure.** Chaque événement est émis puis attendu ; rien n'est accumulé. Limite connue : le reranking
  CPU n'est pas borné en concurrence ; plusieurs requêtes simultanées se partagent le CPU et allongent chacune
  la latence. Piste : un sémaphore et un GPU.
- **Latence.** Le SLA de 800 ms sur le premier token n'est pas tenu : le reranking sur CPU dure environ 25 à 30 s.
  Les événements `status` rendent l'attente visible ; la latence par étape est dans l'événement `done`.
- **Erreurs.** Handlers globaux : 422 de validation et 500 normalisés, aucune stack trace envoyée au client ;
  une panne du LLM pendant le flux devient un événement `error` lisible.
