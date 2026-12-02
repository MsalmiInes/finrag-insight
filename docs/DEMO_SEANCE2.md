# Démo de la Séance 2 : à partir de zéro

Deux scénarios. A : machine déjà préparée (jour J). B : machine vierge.

## A. Machine préparée (10 minutes avant la démo)

```bash
cd ~/projects/mon-projet-rag
docker compose up -d
bash scripts/demo_check.sh --run
```

Le script vérifie `.env`, Docker, les deux services, la collection (6 143 points, 6 143 vecteurs indexés HNSW, statut green), puis lance la recherche interactive (environ 33 s de démarrage : attendre `Modèle prêt`). Ouvrir aussi `http://localhost:6333/dashboard` dans le navigateur et un second terminal pour `docker compose ps`.

## B. Machine vierge

1. Cloner et installer (le dépôt est privé : `gh auth login` d'abord).
```bash
git clone https://github.com/MsalmiInes/finrag-insight.git && cd finrag-insight
python3 -m venv .venv && source .venv/bin/activate
pip install torch --index-url https://download.pytorch.org/whl/cpu
pip install -r requirements.txt
cp -n .env.example .env     # puis renseigner POSTGRES_PASSWORD dans .env
docker compose up -d && docker compose ps
```
2. Le modèle bge-m3 (environ 2,3 Go) se télécharge au premier lancement de `search_test.py`.
3. Données : restaurer le snapshot (fichier de sauvegarde fourni par l'équipe, à placer dans `~/backups`). **Tester d'abord sur une collection de test**, sans toucher `finrag_docs` :
```bash
SNAP=$(ls -t ~/backups/*.snapshot | head -1)
curl -s -X POST "http://localhost:6333/collections/finrag_restore_test/snapshots/upload?priority=snapshot" -H "Content-Type: multipart/form-data" -F "snapshot=@$SNAP"
curl -s http://localhost:6333/collections/finrag_restore_test | python3 -c "import sys,json; r=json.load(sys.stdin)['result']; print('points:', r['points_count'], '| HNSW:', r.get('indexed_vectors_count'), '| statut:', r['status'])"
curl -s -X DELETE http://localhost:6333/collections/finrag_restore_test
```
Si le test affiche 6143 points, répéter avec `finrag_docs` à la place de `finrag_restore_test` (uniquement si `finrag_docs` n'existe pas ou est vide), puis `bash scripts/demo_check.sh`.
4. Sans snapshot : ré-ingérer le corpus (6 h 18 sur CPU, PDF à retélécharger depuis `data/raw/README.md`) :
`nohup python scripts/ingest.py --collection finrag_docs --recreate --resume > logs/ingest_full.log 2>&1 &`

## Déroulé de la démo (4 minutes)

| Min | Action | À dire |
| :-: | :-- | :-- |
| 1 | Aucune commande | 3 DEU 2024, 1 722 pages, 6 143 chunks dont 1 839 tableaux. Un chunk ne traverse jamais une page (page citée exacte). Texte : 512 tokens, 64 de chevauchement. Tableaux : reconstruits ligne par ligne, gardés entiers. |
| 2 | Terminal 2 : `docker compose ps` ; dashboard de la collection | Deux services healthy, 6 143 points, dimension 1024, Cosine, 6 143 vecteurs indexés, payload d'un point. |
| 3 | Terminal 1 (une ligne à la fois) : `/societe totalenergies`, puis « Quels sont les principaux facteurs de risque liés au climat ? » ; `/reset`, puis « dette nette » | Le filtre restreint à une société. Sans filtre, le Top-5 mélange TotalEnergies et LVMH, avec page et score. |
| 4 | Questions | Voir le tableau suivant. |

## Plan B

| Symptôme | Action |
| :-- | :-- |
| `POSTGRES_PASSWORD is missing` | Le `.env` a été écrasé. Relire le mot de passe du conteneur existant : `docker inspect finrag-postgres --format '{{range .Config.Env}}{{println .}}{{end}}' \| grep POSTGRES_PASSWORD` puis le remettre dans `.env` |
| Docker ne répond pas | Lancer Docker Desktop, attendre l'icône verte |
| Qdrant `unhealthy` | `docker compose restart qdrant`, attendre 20 s |
| Collection absente ou vide | Restaurer le snapshot (scénario B, étape 3) |
| HNSW à 0 vecteurs indexés | Abaisser le seuil : `python -c "from qdrant_client import QdrantClient; from qdrant_client.http import models as qm; QdrantClient('localhost', port=6333).update_collection('finrag_docs', optimizers_config=qm.OptimizersConfigDiff(indexing_threshold=1000))"`, attendre le statut green |
| Démarrage très long | Fermer les autres applications (8 Go de mémoire), attendre `Modèle prêt` |
| Résultat décevant (cas Orange) | Le présenter comme limite connue : la bonne page arrive au rang 19, ce que la S3 doit corriger |

**Ne jamais** : `docker compose down -v` (supprime les vecteurs), `ingest.py --recreate` pendant une démo, coller le contenu de `.env` quelque part.

## Questions probables

| Question | Réponse (chiffres mesurés) |
| :-- | :-- |
| Pourquoi Cosine ? | Insensible à la norme du vecteur ; nos vecteurs sont normalisés, donc équivalent au produit scalaire. |
| `m=16`, `ef_construct=100` ? | `m` : liens par nœud ; `ef_construct` : candidats à la construction. Plus haut = meilleur rappel, plus de mémoire et de temps de construction. |
| L'index HNSW est-il utilisé ? | Oui : 6 143 vecteurs sur 6 143 sont indexés. Qdrant ne le construisait pas par défaut (6 segments sous son seuil) : nous avons abaissé `indexing_threshold` à 1 000 Ko. |
| Mémoire ? | 6 143 × 1 024 × 4 octets, soit environ 25 Mo de vecteurs ; à 2,1 millions de chunks environ 8,6 Go, divisé par environ 4 en quantification int8. |
| Pourquoi 512 tokens ? | Choix a priori ; le benchmark 256/512 sur 10 questions est saturé (Recall 100 %), nous le rejouons en S3. |
| Latence ? | Embedding 0,42 à 0,49 s + recherche 0,23 à 0,32 s avant reranking et LLM : l'objectif de 800 ms est à risque, à mesurer sur 20 requêtes. |
| Limites ? | `exercice` désigne le document, pas l'année des chiffres ; en-têtes de page répétés ; en-têtes de tableaux éclatés ; cas Orange (rang 19). |
