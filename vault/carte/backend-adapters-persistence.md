<!-- GENERE par scripts/vault/generate_map.py - ne pas editer a la main. Toute modification sera ecrasee a la prochaine generation. -->

# backend/adapters/persistence

Couche **backend** - 29 fichiers, 3636 lignes.

## Fichiers

- `backend/adapters/persistence/__init__.py` (1 l.)
- `backend/adapters/persistence/cache_constants.py` (26 l.)
- `backend/adapters/persistence/colbert_adapter.py` (148 l.)
- `backend/adapters/persistence/django_achievement_adapter.py` (53 l.)
- `backend/adapters/persistence/django_cache_state_adapter.py` (15 l.)
- `backend/adapters/persistence/django_drift_baseline_store.py` (21 l.)
- `backend/adapters/persistence/django_eval_adapter.py` (36 l.)
- `backend/adapters/persistence/django_feedback_adapter.py` (92 l.)
- `backend/adapters/persistence/django_gold_dataset_adapter.py` (132 l.)
- `backend/adapters/persistence/django_manga_category_repository_adapter.py` (106 l.)
- `backend/adapters/persistence/django_manga_progress_repository_adapter.py` (208 l.)
- `backend/adapters/persistence/django_manga_repository_adapter.py` (64 l.)
- `backend/adapters/persistence/django_profile_adapter.py` (42 l.)
- `backend/adapters/persistence/django_repository_adapter.py` (269 l.)
- `backend/adapters/persistence/django_safety_adapter.py` (104 l.)
- `backend/adapters/persistence/django_semantic_cache_adapter.py` (85 l.)
- `backend/adapters/persistence/django_tracker_repository_adapter.py` (65 l.)
- `backend/adapters/persistence/django_usage_adapter.py` (136 l.)
- `backend/adapters/persistence/django_voice_profile_adapter.py` (38 l.)
- `backend/adapters/persistence/fandom_adapter.py` (107 l.)
- `backend/adapters/persistence/feature_store_adapter.py` (43 l.)
- `backend/adapters/persistence/neo4j_graph_adapter.py` (157 l.)
- `backend/adapters/persistence/pg_vector_store_adapter.py` (121 l.)
- `backend/adapters/persistence/pgvector_repository_adapter.py` (544 l.)
- `backend/adapters/persistence/pipeline_sync_adapter.py` (33 l.)
- `backend/adapters/persistence/session_state_adapter.py` (28 l.)
- `backend/adapters/persistence/suwayomi_adapter.py` (699 l.)
- `backend/adapters/persistence/unified_repository_adapter.py` (129 l.)
- `backend/adapters/persistence/web_search_adapter.py` (134 l.)

## Depend de

- [[backend-adapters-infrastructure]]
- [[backend-api-animetix-models]]
- [[backend-core]]
- [[backend-core-domain]]
- [[backend-core-domain-entities]]
- [[backend-core-domain-services]]
- [[backend-core-ports]]
- [[backend-core-utils]]
- [[backend-pipeline]]

## Utilise par

- [[backend-api-animetix-api]]
- [[backend-api-animetix-api-core]]
- [[backend-api-animetix-api-core-manga]]
- [[backend-api-animetix-consumers]]
- [[backend-api-animetix-management-commands]]
- [[backend-api-animetix-models]]
- [[backend-core-domain-services]]
