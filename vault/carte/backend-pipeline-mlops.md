<!-- GENERE par scripts/vault/generate_map.py - ne pas editer a la main. Toute modification sera ecrasee a la prochaine generation. -->

# backend/pipeline/mlops

Couche **backend** - 31 fichiers, 7954 lignes.

## Fichiers

- `backend/pipeline/mlops/__init__.py` (1 l.)
- `backend/pipeline/mlops/continuous_pretraining.py` (110 l.)
- `backend/pipeline/mlops/creators_db.py` (17 l.)
- `backend/pipeline/mlops/dpo_dataset_compiler.py` (1093 l.)
- `backend/pipeline/mlops/dpo_feedback_loop.py` (25 l.)
- `backend/pipeline/mlops/evaluation_metrics.py` (381 l.)
- `backend/pipeline/mlops/fandom_lore_scraper.py` (300 l.)
- `backend/pipeline/mlops/finetuning_dataset.py` (871 l.)
- `backend/pipeline/mlops/french_market_db.py` (24 l.)
- `backend/pipeline/mlops/graph_community_partitioner.py` (481 l.)
- `backend/pipeline/mlops/graph_healer.py` (87 l.)
- `backend/pipeline/mlops/index_otaku_knowledge.py` (305 l.)
- `backend/pipeline/mlops/japanese_market_db.py` (326 l.)
- `backend/pipeline/mlops/latent_space_viz.py` (100 l.)
- `backend/pipeline/mlops/lore_ingestion_beam.py` (268 l.)
- `backend/pipeline/mlops/magazines_and_awards_db.py` (355 l.)
- `backend/pipeline/mlops/merge_lora_weights.py` (82 l.)
- `backend/pipeline/mlops/otaku_concepts.py` (26 l.)
- `backend/pipeline/mlops/remote_train_expert.py` (107 l.)
- `backend/pipeline/mlops/rlhf_pipeline.py` (153 l.)
- `backend/pipeline/mlops/run_provenance.py` (84 l.)
- `backend/pipeline/mlops/semantic_drift_analyzer.py` (604 l.)
- `backend/pipeline/mlops/songs_and_seiyuu_db.py` (355 l.)
- `backend/pipeline/mlops/test_expert_model.py` (60 l.)
- `backend/pipeline/mlops/train_embeddings.py` (168 l.)
- `backend/pipeline/mlops/train_expert_model.py` (444 l.)
- `backend/pipeline/mlops/train_preference.py` (396 l.)
- `backend/pipeline/mlops/transmedia_db.py` (412 l.)
- `backend/pipeline/mlops/trl_ops.py` (61 l.)
- `backend/pipeline/mlops/vertex_pipelines.py` (124 l.)
- `backend/pipeline/mlops/volumes_and_episodes_db.py` (134 l.)

## Depend de

- [[backend-api-animetix]]
- [[backend-api-animetix-models]]
- [[backend-core-domain-services]]
- [[backend-core-ports]]
- [[backend-core-utils]]
- [[backend-pipeline]]
- [[backend-pipeline-mlops-ft_dataset]]
- [[backend-scripts]]

## Utilise par

- [[backend-adapters]]
- [[backend-api-animetix-api]]
- [[backend-api-animetix-management-commands]]
- [[backend-api-animetix-tasks]]
- [[backend-pipeline-mlops-ft_dataset]]
