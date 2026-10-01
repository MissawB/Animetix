<!-- GENERE par scripts/vault/generate_map.py - ne pas editer a la main. Toute modification sera ecrasee a la prochaine generation. -->

# backend/core/ports

Couche **backend** - 33 fichiers, 1812 lignes.

## Fichiers

- `backend/core/ports/__init__.py` (1 l.)
- `backend/core/ports/achievement_port.py` (44 l.)
- `backend/core/ports/cache_port.py` (21 l.)
- `backend/core/ports/compute_lifecycle_port.py` (80 l.)
- `backend/core/ports/config_port.py` (27 l.)
- `backend/core/ports/eval_port.py` (33 l.)
- `backend/core/ports/fandom_port.py` (14 l.)
- `backend/core/ports/feature_store_port.py` (21 l.)
- `backend/core/ports/feedback_port.py` (29 l.)
- `backend/core/ports/game_state_port.py` (29 l.)
- `backend/core/ports/generic_cache_port.py` (55 l.)
- `backend/core/ports/gold_dataset_port.py` (59 l.)
- `backend/core/ports/graph_database_port.py` (34 l.)
- `backend/core/ports/graph_persistence_port.py` (115 l.)
- `backend/core/ports/inference_port.py` (455 l.)
- `backend/core/ports/manga_category_repository_port.py` (63 l.)
- `backend/core/ports/manga_progress_repository_port.py` (54 l.)
- `backend/core/ports/manga_repository_port.py` (43 l.)
- `backend/core/ports/mlops_port.py` (34 l.)
- `backend/core/ports/notification_port.py` (21 l.)
- `backend/core/ports/prompt_classifier_port.py` (46 l.)
- `backend/core/ports/repository_port.py` (132 l.)
- `backend/core/ports/safety_port.py` (33 l.)
- `backend/core/ports/state_port.py` (19 l.)
- `backend/core/ports/suwayomi_port.py` (101 l.)
- `backend/core/ports/sync_port.py` (14 l.)
- `backend/core/ports/tracker_port.py` (23 l.)
- `backend/core/ports/tracker_repository_port.py` (47 l.)
- `backend/core/ports/usage_port.py` (43 l.)
- `backend/core/ports/user_context_port.py` (21 l.)
- `backend/core/ports/vector_store_port.py` (63 l.)
- `backend/core/ports/voice_profile_port.py` (24 l.)
- `backend/core/ports/web_search_port.py` (14 l.)

## Depend de

- [[backend-core-domain-entities]]

## Utilise par

- [[backend-adapters]]
- [[backend-adapters-inference]]
- [[backend-adapters-infrastructure]]
- [[backend-adapters-persistence]]
- [[backend-adapters-trackers]]
- [[backend-api-animetix-api]]
- [[backend-api-animetix-api-core]]
- [[backend-api-animetix-api-games]]
- [[backend-api-animetix-api-labs]]
- [[backend-api-animetix-api-social]]
- [[backend-api-animetix-tasks]]
- [[backend-core]]
- [[backend-core-domain-services]]
- [[backend-core-domain-services-creative]]
- [[backend-core-domain-services-neuro_symbolic]]
- [[backend-core-domain-services-rag]]
- [[backend-core-domain-services-rag-agents]]
- [[backend-pipeline]]
- [[backend-pipeline-mlops]]
