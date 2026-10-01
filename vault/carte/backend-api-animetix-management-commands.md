<!-- GENERE par scripts/vault/generate_map.py - ne pas editer a la main. Toute modification sera ecrasee a la prochaine generation. -->

# backend/api/animetix/management/commands

Couche **backend** - 29 fichiers, 3335 lignes.

## Fichiers

- `backend/api/animetix/management/commands/__init__.py` (1 l.)
- `backend/api/animetix/management/commands/backfill_akinetix_attributes.py` (155 l.)
- `backend/api/animetix/management/commands/build_latent_space.py` (102 l.)
- `backend/api/animetix/management/commands/build_media_neighbours.py` (97 l.)
- `backend/api/animetix/management/commands/build_sketchix_subjects.py` (174 l.)
- `backend/api/animetix/management/commands/build_text_index.py` (126 l.)
- `backend/api/animetix/management/commands/build_visual_index.py` (188 l.)
- `backend/api/animetix/management/commands/check_db_status.py` (86 l.)
- `backend/api/animetix/management/commands/expand_akinetix_fine_attributes.py` (97 l.)
- `backend/api/animetix/management/commands/export_rlhf_data.py` (54 l.)
- `backend/api/animetix/management/commands/generate_drift_baselines.py` (61 l.)
- `backend/api/animetix/management/commands/generate_offline_db.py` (140 l.)
- `backend/api/animetix/management/commands/generate_world_map.py` (67 l.)
- `backend/api/animetix/management/commands/index_voice_datasets.py` (139 l.)
- `backend/api/animetix/management/commands/ping_graph.py` (41 l.)
- `backend/api/animetix/management/commands/precompute_vsbattle_sheets.py` (154 l.)
- `backend/api/animetix/management/commands/reconcile_db.py` (145 l.)
- `backend/api/animetix/management/commands/restore_brain_service.py` (29 l.)
- `backend/api/animetix/management/commands/run_data_quality_tests.py` (175 l.)
- `backend/api/animetix/management/commands/run_rag_ablation.py` (107 l.)
- `backend/api/animetix/management/commands/run_red_teaming.py` (79 l.)
- `backend/api/animetix/management/commands/run_scheduled_task.py` (54 l.)
- `backend/api/animetix/management/commands/seed_achievements.py` (136 l.)
- `backend/api/animetix/management/commands/sync_bigquery_recommendations.py` (118 l.)
- `backend/api/animetix/management/commands/sync_catalog.py` (444 l.)
- `backend/api/animetix/management/commands/sync_covers.py` (108 l.)
- `backend/api/animetix/management/commands/sync_gold_ground_truth.py` (47 l.)
- `backend/api/animetix/management/commands/sync_graph.py` (78 l.)
- `backend/api/animetix/management/commands/translate_synopses.py` (133 l.)

## Depend de

- [[backend-adapters-persistence]]
- [[backend-api-animetix]]
- [[backend-api-animetix-api]]
- [[backend-api-animetix-models]]
- [[backend-api-animetix-seo]]
- [[backend-api-animetix-services]]
- [[backend-api-animetix-tasks]]
- [[backend-core-domain-services]]
- [[backend-core-domain-services-akinetix]]
- [[backend-core-utils]]
- [[backend-pipeline]]
- [[backend-pipeline-mlops]]
- [[backend-scripts]]

## Utilise par

- (rien)
