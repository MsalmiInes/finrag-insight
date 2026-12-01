# Benchmark de chunking (Séance 2), 2026-12-01

Questions : 10 | Modèle : BAAI/bge-m3 | Top-k : 10 | Pertinence = bonne page (proxy au niveau page).

| Taille de chunk (texte) | Collection | Chunks | Recall@5 | Recall@10 | MRR |
| :-: | :-- | :-: | :-: | :-: | :-: |
| 512 | finrag_test | 101 | 100% | 100% | 0.758 |
| 256 | finrag_test_256 | 148 | 100% | 100% | 0.803 |

## Détail par question (rang du premier chunk de la bonne page ; `-` = absent du Top-10)

| # | Question | Page réf. | Rang 512 | Rang 256 |
| :-: | :-- | :-: | :-: | :-: |
| 1 | Quelle est la consommation totale d'énergie du groupe LVMH en 2024 (en MWh) ? | 19 | 4 | 5 |
| 2 | Quel est le niveau des émissions de GES du scope 1 de LVMH en 2024, en tCO2e ? | 13 | 1 | 1 |
| 3 | Quelle part des émissions de GES du scope 3 de LVMH en 2024 provient du groupe d'activités | 16 | 1 | 1 |
| 4 | Quelles sont les émissions de GES du transport aérien du groupe d'activités Mode et Maroqu | 16 | 1 | 1 |
| 5 | Quel objectif de réduction des émissions de GES des scopes 1 et 2 LVMH vise-t-il pour 2030 | 13 | 3 | 3 |
| 6 | Dans le cadre de quelle stratégie LVMH a-t-il estimé en 2024 une partie des coûts futurs d | 4 | 2 | 1 |
| 7 | Quelle quantité totale de cuivre est utilisée au-delà des seuils réglementaires par certai | 26 | 1 | 2 |
| 8 | En quelle année LVMH a-t-il mis en place un fonds carbone interne ? | 8 | 2 | 1 |
| 9 | Quelle instance de gouvernance supervise l'application de la feuille de route climatique d | 6 | 1 | 1 |
| 10 | Quelle proportion des livraisons finales de Dior en Chine est réalisée sans moteur thermiq | 10 | 1 | 1 |

## Limites

- Avec 10 questions, une seule question pèse 10% de Recall : les écarts de quelques points ne sont pas statistiquement significatifs.
- Seuls les chunks de **texte** changent de taille ; les tableaux gardent leur taille (jusqu'à 1 024 tokens) dans toutes les collections.
- Pertinence mesurée au niveau de la page : un chunk de la bonne page peut ne pas contenir la réponse exacte.
- Échantillon de 31 pages d'un seul document : à refaire sur le corpus complet avec le Golden Dataset en S3.

## Conclusion

- Recall@5 et Recall@10 valent 100 % pour 256 et 512 tokens : le benchmark est saturé (le Top-10 représente 7 à 10 % de collections de 101 à 148 chunks). Il ne départage pas les deux tailles.
- MRR : 0,758 (512) contre 0,803 (256). L'écart de 0,045 vient de 4 questions sur 10 : 256 est meilleur sur 2 (Q6, Q8), 512 sur 2 (Q1, Q7), égalité sur 6. Il n'est pas significatif.
- Décision : conserver 512 tokens (corpus déjà ingéré à cette taille en 6 h 18). La comparaison sera rejouée sur le corpus complet avec le Golden Dataset (30 à 50 questions, 3 sociétés) en S3, avant toute ré-ingestion.
- Points faibles à suivre : Q1 (consommation totale d'énergie, rang 4 et 5) et Q5 (objectif 2030 des scopes 1 et 2, rang 3), deux questions sur des tableaux.
