# Corpus FinRAG-Insight

Documents d'enregistrement universels (DEU) 2024 publics, en français.
Les PDF ne sont pas versionnés (taille) : les retélécharger depuis les sources ci-dessous.

| Fichier | Société | Exercice | Source (URL) | Pages |
| :--- | :--- | :-: | :--- | :-: |
| totalenergies_2024.pdf | TotalEnergies | 2024 | https://totalenergies.com/system/files/documents/totalenergies_document-enregistrement-universel-2024_2025_fr.pdf | 680 |
| lvmh_2024.pdf | LVMH | 2024 | https://www.lvmh.com/en/press/key-documents (page officielle, rubrique Publications) | 484 |
| orange_2024.pdf | Orange | 2024 | https://assets.orange.com/medias/domain12751/media101349/404737-yf5e7h0wx1-75.pdf | 558 |

**Convention de citation :** les numéros de page cités par FinRAG-Insight sont les numéros de page du fichier PDF (et non la pagination imprimée, décalée de quelques pages).

## Statistiques d'ingestion (collection `finrag_docs`, 30/11/2026)

| Société | Pages | Chunks | dont texte | dont tableaux |
| :--- | :-: | :-: | :-: | :-: |
| LVMH | 484 | 1 478 | 933 | 545 |
| Orange | 558 | 2 147 | 1 642 | 505 |
| TotalEnergies | 680 | 2 518 | 1 729 | 789 |
| **Total** | **1 722** | **6 143** | **4 304** | **1 839** |

Paramètres : chunks de 512 tokens (chevauchement 64), tableaux reconstruits ligne par ligne, modèle BAAI/bge-m3 (1 024 dimensions), distance Cosine, HNSW m=16 et ef_construct=100. Durée d'ingestion : 6 h 18 sur CPU (6 threads).
