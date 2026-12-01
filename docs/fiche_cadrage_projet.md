# Fiche de Cadrage d'Ingénierie — Projet Fédérateur AI-BD_BI
## Spécification du Moteur RAG / Data Intelligent

---

### 1. Fiche d'Identité du Projet

- **Nom du Projet :** `FinRAG-Insight`
- **Membres de l'Équipe :**
  1. Msalmi Ines — Rôle : Lead Data / Retrieval (ingestion, chunking, embeddings, Qdrant, hybrid search, reranker, évaluation Ragas)
  2. Chiheb Aouadi — Rôle : Lead Backend / MLOps (FastAPI, SSE, évaluation Ragas, tracing)
  3. Semah Yakoubi — Rôle : Lead Frontend / Infra (interface React, Docker, CI/CD)
- **Lien du Dépôt GitHub :** `https://github.com/MsalmiInes/finrag-insight`
- **Branche de travail principale :** `main` (protégée)

---

### 2. Cadrage du Problème Métier ("Problem-First")

#### 2.1 Persona Cible & Contexte Opérationnel
- **Utilisateur visé :** Analyste financier buy-side dans un fonds d'investissement, qui compare plusieurs sociétés cotées du CAC 40 pendant la saison des résultats.
- **Point de douleur majeur (*Pain point*) :** Pour chaque société, il doit parcourir un document d'enregistrement universel de 480 à 680 pages afin de retrouver l'endettement net, les engagements hors-bilan, les covenants et les risques déclarés. Comparer 5 sociétés représente plusieurs heures de lecture manuelle, sans garantie de citer la bonne page.
- **Limite des approches classiques (Pourquoi l'IA générative ?) :**
  - Synonymes financiers : « dette nette », « endettement financier net » et « net debt » désignent la même notion, Ctrl+F ou Elasticsearch seul les manque.
  - Tableaux multi-lignes : le chiffre est séparé de son libellé et de son exercice, ce qui casse le contexte.
  - Questions sémantiques croisées (ex. « Quels risques ont augmenté entre 2023 et 2024 ? ») : impossibles par mots-clés.
  - Besoin de traçabilité : chaque réponse doit citer le document et la page source.

#### 2.2 Proposition de Valeur
Fournir une interface de recherche augmentée en streaming, capable d'extraire, synthétiser et citer avec précision de page les engagements financiers des sociétés du corpus, avec un score de fidélité Ragas supérieur ou égal à 0.85.

---

### 3. Données & Volumétrie

- **Format des données sources :** `[x] PDF multi-colonnes` `[ ] JSON/CSV` `[ ] Tables relationnelles SQL` `[ ] Markdown` `[ ] Images/Scans`
- **Source :** Documents d'enregistrement universels (DEU/URD) publics, en français, téléchargés sur les sites « Investisseurs » des sociétés.
- **Volumétrie initiale (PoC S1-S3) :** 3 sociétés (TotalEnergies, LVMH, Orange) x 1 exercice (2024), soit 3 documents / 1 722 pages / **6 143 chunks mesurés** après ingestion (environ 3,6 chunks par page, soit environ 2 050 chunks par document).
- **Volumétrie cible en production :** 1 000 documents / environ 2 100 000 chunks (ratio mesuré : environ 2 050 chunks par document ; l'hypothèse initiale de 10 000 documents donnerait environ 20 millions de chunks).
- **Limite connue :** le champ `exercice` du payload est celui du document ; un DEU 2024 contient aussi des tableaux comparatifs 2023 et 2022 (observé page 521 du DEU TotalEnergies). Filtrer par `exercice` sélectionne donc le document, pas l'année des chiffres.
- **Fréquence de mise à jour des données :** `[ ] Batch quotidien` `[ ] Temps réel / Streaming` `[x] Statique` (ré-ingestion en batch à chaque nouvelle publication annuelle)
- **Golden Dataset :** 30 à 50 questions-réponses annotées (question, réponse attendue, document et page de référence), couvrant questions factuelles (tableaux), textuelles et multi-sources.

---

### 4. Architecture Technique & Composants RAG

- **Stratégie de Chunking :** `[x] Recursive Character` `[ ] Semantic Chunking` `[ ] Parent-Document / Hierarchical` (variante *Table-Aware*, bornée par page)
  - *Taille de chunk visée :* 512 tokens (comptés avec le tokenizer de bge-m3) | *Overlap :* 64 tokens
  - Un chunk ne traverse jamais une page : la page citée est exacte.
  - Les tableaux sont reconstruits ligne par ligne en Markdown, avec leur titre : un tableau = un chunk (au-delà de 1024 tokens, découpe par lignes avec l'en-tête répété), pour ne jamais séparer un chiffre de son libellé.
  - *Parent-Document* écarté pour le PoC (S2) ; à évaluer au benchmark de la S3 si le Recall@5 n'atteint pas l'objectif.
- **Modèle d'Embeddings :** `BAAI/bge-m3` (Dimension : 1024), multilingue, adapté au français.
- **Recherche hybride :** vecteurs denses + vecteurs sparse BM25, fusionnés par RRF (Reciprocal Rank Fusion). Top-20 initial.
- **Base Vectorielle retenue :** `[x] Qdrant` `[ ] Milvus` `[ ] pgvector`
  - *Justification du choix :* Qdrant gère nativement les vecteurs denses et sparse dans la même collection (hybrid search), filtre efficacement par métadonnées (société, exercice, page), propose un index HNSW et se lance en une commande via Docker Compose.
- **Reranker (Cross-Encoder) :** `BAAI/bge-reranker-base`, qui réduit le Top-20 au Top-5.
- **LLM de Génération :** LLM via API (Mistral ou Claude), derrière une interface abstraite pour pouvoir changer de modèle. Un LLM local type vLLM est écarté (pas de GPU garanti).
- **Backend / Frontend :** FastAPI async + Pydantic v2, streaming SSE, interface React (Next.js), PostgreSQL pour l'historique.

---

### 5. Métriques Quantitatives & SLAs

| Métrique | Définition / Outil | Objectif Cible (KPI) |
| :--- | :--- | :---: |
| **Recall@10 (Retrieval)** | Présence du document de vérité dans le top-10 | $\ge 85\%$ |
| **Recall@5 (après reranking)** | Présence du document de vérité dans le top-5 | $\ge 80\%$ |
| **NDCG@10 (Retrieval)** | Qualité du classement : les passages pertinents sont-ils en tête ? | $\ge 0.70$ *(hypothèse, à calibrer au benchmark S3)* |
| **Context Recall (Ragas)** | Part des informations de la réponse de référence couvertes par les passages récupérés | $\ge 0.80$ / 1.00 |
| **Faithfulness (Ragas)** | Absence d'hallucinations non sourcées | $\ge 0.85$ / 1.00 |
| **Answer Relevance (Ragas)** | Adéquation directe à la question posée | $\ge 0.80$ / 1.00 |
| **Latence First-Token (TTFT)** | Temps d'affichage du premier token en streaming | $< 800$ ms |
| **Latence E2E P95** | Temps total de complétion de la requête | $< 3.5$ s |

Toutes les mesures sont calculées sur le Golden Dataset (aucune affirmation « à l'œil »).

---

### 6. Gestion des Risques & Garde-fous

- **Prévention des Hallucinations :** Injection systématique de la directive : *"Si l'information n'est pas présente dans les extraits ci-dessus, répondez explicitement que le corpus ne permet pas de conclure."* Citation obligatoire du document et de la page.
- **Erreurs sur les chiffres (tableaux mal extraits) :** Vérification manuelle d'un échantillon de tableaux après ingestion, conservation de l'exercice et de l'unité dans les métadonnées.
- **Protection des Secrets :** Utilisation exclusive de variables d'environnement via `.env` (aucun token dans le code source, `.env` dans le `.gitignore`).
- **Isolation Réseau :** Base vectorielle et base PostgreSQL confinées dans le réseau Docker dédié `backend-net`, ports exposés uniquement sur 127.0.0.1.
- **Données personnelles (PII) et accès :** le corpus ne contient que des documents publics (DEU) ; ils citent des noms de dirigeants et d'administrateurs, informations publiques, mais aucune donnée interne ou confidentielle. Pas de filtrage PII au PoC (risque jugé faible) ; il sera ajouté si des documents internes rejoignent le corpus. Accès : dépôt GitHub privé, services non exposés au réseau.
- **Latence :** Le reranker tournant sur CPU peut menacer le SLA de 800 ms ; la latence sera mesurée par étape (embedding, recherche, reranking, LLM) dès la S3. *Mesure S2 (CPU, modèle déjà chargé, 2 requêtes seulement) : embedding de la question 0,42 à 0,49 s + recherche Qdrant 0,23 à 0,32 s, soit environ 0,66 à 0,81 s avant même le reranking et le LLM : le SLA de 800 ms sur le premier token est donc à risque ; à mesurer sur au moins 20 requêtes en S4 (médiane et P95).*
