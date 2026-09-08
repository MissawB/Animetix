<!-- GENERE par scripts/vault/generate_map.py - ne pas editer a la main. Toute modification sera ecrasee a la prochaine generation. -->

# backend/pipeline

Couche **backend** - 16 fichiers, 3652 lignes.

## Fichiers

- `backend/pipeline/__init__.py` (1 l.)
- `backend/pipeline/advanced_scrapers.py` (423 l.)
- `backend/pipeline/backfill_scores.py` (181 l.)
- `backend/pipeline/data_intelligence.py` (103 l.)
- `backend/pipeline/enrich_db_scraper.py` (320 l.)
- `backend/pipeline/enrich_graph_ai.py` (212 l.)
- `backend/pipeline/expert_enrichment.py` (116 l.)
- `backend/pipeline/expert_scrapers.py` (403 l.)
- `backend/pipeline/jikan_enrichment.py` (168 l.)
- `backend/pipeline/link_cross_media.py` (78 l.)
- `backend/pipeline/logging_setup.py` (19 l.)
- `backend/pipeline/models_registry.py` (69 l.)
- `backend/pipeline/neo4j_client.py` (477 l.)
- `backend/pipeline/neo4j_sync.py` (92 l.)
- `backend/pipeline/specialized_scrapers.py` (401 l.)
- `backend/pipeline/vector_client.py` (589 l.)

## Depend de

- [[backend-api-animetix]]
- [[backend-api-animetix-models]]
- [[backend-core-ports]]
- [[backend-core-utils]]

## Utilise par

- [[backend-adapters-persistence]]
- [[backend-api-animetix-management-commands]]
- [[backend-pipeline-anime]]
- [[backend-pipeline-characters]]
- [[backend-pipeline-evaluation]]
- [[backend-pipeline-manga]]
- [[backend-pipeline-mlops]]
