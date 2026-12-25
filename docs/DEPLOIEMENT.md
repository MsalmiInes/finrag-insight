# Déploiement conteneurisé (Séance 7)

## 1. Préparer
```bash
cp .env.prod.example .env.prod      # puis remplir POSTGRES_PASSWORD et LLM_API_KEY (jamais commité)
```
Vérifier que `.env.prod` est ignoré par Git : `git check-ignore .env.prod` doit afficher le nom du fichier
(sinon ajouter `.env.prod` au `.gitignore`).

## 2. Démarrer la pile
```bash
docker compose --env-file .env.prod -f docker-compose.prod.yml up --build -d
docker compose -f docker-compose.prod.yml ps      # tous les services doivent être « Up (healthy) »
```
Le premier démarrage du backend télécharge bge-m3 et le Cross-Encoder dans le volume `hf_cache` : compter plusieurs
minutes. Le démarrage suivant est rapide.

## 3. Charger les données dans Qdrant (volume neuf = collection vide)
Le plus rapide : un snapshot de l'ancienne instance (celle de ta pile de développement, port 6333).
```bash
curl -X POST http://localhost:6333/collections/finrag_docs/snapshots      # sur l'ANCIENNE instance -> note le nom du fichier
curl -o finrag.snapshot http://localhost:6333/collections/finrag_docs/snapshots/NOM_DU_SNAPSHOT
# arrêter l'ancienne instance, démarrer la nouvelle pile, puis :
curl -X POST "http://localhost:6333/collections/finrag_docs/snapshots/upload?priority=snapshot" \
     -H "Content-Type: multipart/form-data" -F "snapshot=@finrag.snapshot"
```
Alternative : relancer `python scripts/ingest.py` (long : 6143 chunks vectorisés sur CPU).
Ensuite : `docker compose -f docker-compose.prod.yml restart backend`, puis vérifier
`curl http://localhost:8000/health` : `"status":"healthy"` quand PostgreSQL, Qdrant et le moteur répondent.

## 4. Vérifier
- UI : http://localhost:3000 — API : http://localhost:8000/docs
- Taille de l'image backend : `docker images finrag-backend` (cible du sujet : < 350 Mo, voir ci-dessous).
- Utilisateur non-root : `docker compose -f docker-compose.prod.yml exec backend id` → `uid=10001`.

## 5. Taille de l'image backend : arbitrage à connaître
Le sujet vise moins de 350 Mo. Notre backend charge **en processus** bge-m3 et le Cross-Encoder, donc torch (CPU) et
sentence-transformers sont indispensables : l'image fait de l'ordre de 1 à 2 Go, pas 350 Mo. Mesures prises : torch CPU
(sans CUDA), dépendances d'évaluation retirées (`requirements-runtime.txt`), multi-stage, modèles hors de l'image (volume).
Pour passer sous 350 Mo il faudrait sortir l'inférence dans un service dédié (ex. Text Embeddings Inference) et garder
une API légère : à présenter au jury comme évolution, avec le compromis (un service de plus, un saut réseau par requête).
