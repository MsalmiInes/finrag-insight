# Fiche d'Évaluation MLOps & Benchmark RAG — Séance 3

## 1. Identité
- **Projet :** FinRAG-Insight
- **Équipe :** Msalmi Ines, Chiheb Aouadi, Semah Yakoubi
- **Bi-Encoder :** BAAI/bge-m3
- **Cross-Encoder :** BAAI/bge-reranker-base
- **LLM évaluateur (juge) :** openai/gpt-oss-20b via Groq (le même modèle génère les réponses et les juge)

## 2. Impact du reranker
**Question de test (Q3) :** « Quelle part des émissions de GES du scope 3 de LVMH en 2024 provient du groupe d'activités Mode et Maroquinerie ? » (réponse attendue : 51 %, page 115)

Chunk cible : lvmh_2024_p115_c317. Rang dense : 1. Rang BM25 : 1. Rang fusion : 1.
Après reranking brut : **rang 8 sur 20** (score 0,8813), donc hors du Top-5 envoyé au LLM.
Après nettoyage de la syntaxe Markdown du tableau avant le reranker : score 0,9777 ; la question est répondue (Faithfulness 1,00).

**Analyse qualitative :** la recherche hybride plaçait le bon tableau en premier, mais le reranker l'écartait : il classe mal les tableaux de chiffres écrits en Markdown. Le nettoyage des barres `|` et `---` a corrigé Q3. Le reranker n'améliore donc pas tous les cas ; il doit être mesuré. Ce réglage a été trouvé sur peu de questions et reste à valider.

## 3. Métriques Ragas (5 questions LVMH, version stable)
| ID | Faithfulness | Answer Relevance | Context Recall |
| :-: | :-: | :-: | :-: |
| Q1 | 1,00 | 0,99 | 1,00 |
| Q2 | 1,00 | 0,90 | 1,00 |
| Q3 | 1,00 | 0,88 | 1,00 |
| Q4 | 0,00 | 0,00 | 0,00 |
| Q5 | 0,00 | 0,00 | 0,00 |
| **Moyenne** | **0,60** (obj. ≥ 0,85) | **0,56** (obj. ≥ 0,80) | **0,60** (obj. ≥ 0,80) |

Objectifs non atteints. Latence moyenne de bout en bout : environ 20,6 s.
Q4 et Q5 : le système répond « Je ne trouve pas cette information » (pas d'invention).

## 4. Latence (une mesure, CPU, 8 Go de mémoire)
| Étape | Mesurée (ms) | Seuil (ms) | Statut |
| :-- | :-: | :-: | :-- |
| 1. Encodage de la requête | 341 | < 30 | Hors SLA |
| 2. Recherche Qdrant | 10 | < 40 | Validé |
| 3. BM25 | 18 | < 15 | Hors SLA (léger) |
| 4. Fusion RRF | < 1 | < 5 | Validé |
| 5. Reranking (20 candidats) | 27 450 | < 150 | Hors SLA |
| 6. Premier token LLM | 678 | < 600 | Hors SLA |
| **Total avant affichage** | ≈ 28 500 | < 1 000 | Non conforme |

Cause principale : le reranking sur CPU. Pistes : GPU, moins de candidats, modèle plus léger.

## 5. Échecs et décisions
1. **Hallucination / erreurs :** aucun chiffre inventé sur Q4 et Q5 (refus de répondre). Avec une variante de fusion testée, Q2 a renvoyé 151 846 tCO2e (valeur 2019) au lieu de 117 510 (2024) : Ragas ne l'a pas détecté, car la Faithfulness mesure la fidélité au contexte, pas l'exactitude.
2. **Décisions :**
   - Diagnostic Q4 (dense 1, BM25 1, fusion 1, reranker 12) et Q5 (dense 18, BM25 3, fusion 7, reranker 12) : le BM25 aide Q5, le reranker dégrade les deux.
   - Nettoyage des tableaux avant reranking : conservé.
   - Fusion reranker + RRF : abandonnée (aucun gain, régression sur Q2).
   - 8 extraits au lieu de 5 : abandonné (aucun gain, une valeur nan).

**Limites :** 5 questions, un seul juge qui est aussi le générateur, LVMH seulement (échantillon de 31 pages), une seule mesure de latence.
