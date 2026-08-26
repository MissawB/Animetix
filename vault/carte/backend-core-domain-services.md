<!-- GENERE par scripts/vault/generate_map.py - ne pas editer a la main. Toute modification sera ecrasee a la prochaine generation. -->

# backend/core/domain/services

Couche **backend** - 90 fichiers, 14909 lignes.

## Fichiers

- `backend/core/domain/services/__init__.py` (4 l.)
- `backend/core/domain/services/achievement_service.py` (119 l.)
- `backend/core/domain/services/advanced_rag_service.py` (432 l.)
- `backend/core/domain/services/advanced_vision_service.py` (149 l.)
- `backend/core/domain/services/agentic_rag_service.py` (550 l.)
- `backend/core/domain/services/akinetix_engine.py` (521 l.)
- `backend/core/domain/services/akinetix_rl_env.py` (129 l.)
- `backend/core/domain/services/akinetix_rl_service.py` (170 l.)
- `backend/core/domain/services/akinetix_service.py` (167 l.)
- `backend/core/domain/services/alert_service.py` (100 l.)
- `backend/core/domain/services/animinator_service.py` (81 l.)
- `backend/core/domain/services/archetype_drift_service.py` (131 l.)
- `backend/core/domain/services/berrix_economy.py` (146 l.)
- `backend/core/domain/services/blind_test_service.py` (126 l.)
- `backend/core/domain/services/catalog_service.py` (206 l.)
- `backend/core/domain/services/cfr_game_solver.py` (156 l.)
- `backend/core/domain/services/cinematic_volumetric_reconstruction_service.py` (120 l.)
- `backend/core/domain/services/companion_service.py` (193 l.)
- `backend/core/domain/services/complexity_analyser.py` (107 l.)
- `backend/core/domain/services/counterfactual_simulator.py` (89 l.)
- `backend/core/domain/services/cove_oracle_service.py` (198 l.)
- `backend/core/domain/services/cover_test_service.py` (136 l.)
- `backend/core/domain/services/distillation_pipeline.py` (197 l.)
- `backend/core/domain/services/domain_synthesizer.py` (309 l.)
- `backend/core/domain/services/dpo_feedback_loop.py` (408 l.)
- `backend/core/domain/services/drift_service.py` (98 l.)
- `backend/core/domain/services/dspy_prompt_optimizer.py` (124 l.)
- `backend/core/domain/services/emoji_service.py` (170 l.)
- `backend/core/domain/services/episodic_memory_compressor.py` (113 l.)
- `backend/core/domain/services/game_service.py` (177 l.)
- `backend/core/domain/services/game_session_service.py` (261 l.)
- `backend/core/domain/services/graph_construction_service.py` (34 l.)
- `backend/core/domain/services/graph_healer_service.py` (208 l.)
- `backend/core/domain/services/graph_health.py` (32 l.)
- `backend/core/domain/services/guardrail_band_policy.py` (44 l.)
- `backend/core/domain/services/guardrail_service.py` (998 l.)
- `backend/core/domain/services/health_dashboard_service.py` (290 l.)
- `backend/core/domain/services/hierarchical_graph_rag.py` (80 l.)
- `backend/core/domain/services/liquid_neural_network.py` (83 l.)
- `backend/core/domain/services/llm_service.py` (410 l.)
- `backend/core/domain/services/long_context_service.py` (92 l.)
- `backend/core/domain/services/long_term_memory_service.py` (83 l.)
- `backend/core/domain/services/manga_category_service.py` (134 l.)
- `backend/core/domain/services/manga_progress_service.py` (210 l.)
- `backend/core/domain/services/manga_service.py` (174 l.)
- `backend/core/domain/services/manga_tracker_service.py` (161 l.)
- `backend/core/domain/services/media_sync_service.py` (33 l.)
- `backend/core/domain/services/multi_agent_bus.py` (233 l.)
- `backend/core/domain/services/multi_lora_manager.py` (68 l.)
- `backend/core/domain/services/multiverse_service.py` (143 l.)
- `backend/core/domain/services/neuro_symbolic_service.py` (64 l.)
- `backend/core/domain/services/neuro_symbolic_user_profiler.py` (122 l.)
- `backend/core/domain/services/neuromorphic_lnn_service.py` (141 l.)
- `backend/core/domain/services/neuromorphic_plasticity_service.py` (183 l.)
- `backend/core/domain/services/observability_service.py` (87 l.)
- `backend/core/domain/services/orchestrator_agent_service.py` (154 l.)
- `backend/core/domain/services/paradox_service.py` (191 l.)
- `backend/core/domain/services/pricing_service.py` (106 l.)
- `backend/core/domain/services/prompt_manager.py` (171 l.)
- `backend/core/domain/services/quantum_cognitive_model.py` (13 l.)
- `backend/core/domain/services/quantum_cognitive_service.py` (132 l.)
- `backend/core/domain/services/rag_orchestrator.py` (65 l.)
- `backend/core/domain/services/ragas_eval_service.py` (193 l.)
- `backend/core/domain/services/ranking_service.py` (40 l.)
- `backend/core/domain/services/reasoning_agent_service.py` (133 l.)
- `backend/core/domain/services/rewarded_ad_verifier.py` (73 l.)
- `backend/core/domain/services/scoring_service.py` (58 l.)
- `backend/core/domain/services/self_evolving_compiler.py` (298 l.)
- `backend/core/domain/services/self_play_debate_service.py` (127 l.)
- `backend/core/domain/services/semantic_cache_service.py` (67 l.)
- `backend/core/domain/services/similarity_service.py` (100 l.)
- `backend/core/domain/services/sota_benchmark_service.py` (98 l.)
- `backend/core/domain/services/source_activation_service.py` (123 l.)
- `backend/core/domain/services/source_discovery_service.py` (193 l.)
- `backend/core/domain/services/spatial_audio_service.py` (49 l.)
- `backend/core/domain/services/spatial_computing_service.py` (84 l.)
- `backend/core/domain/services/star_mlops_service.py` (118 l.)
- `backend/core/domain/services/star_reasoner_service.py` (98 l.)
- `backend/core/domain/services/swarm_consensus.py` (387 l.)
- `backend/core/domain/services/synopsis_translator.py` (41 l.)
- `backend/core/domain/services/synthetic_promotion_service.py` (83 l.)
- `backend/core/domain/services/translation_service.py` (54 l.)
- `backend/core/domain/services/tree_of_thoughts_service.py` (359 l.)
- `backend/core/domain/services/undercover_service.py` (443 l.)
- `backend/core/domain/services/validation_gate.py` (143 l.)
- `backend/core/domain/services/vision_quest_service.py` (46 l.)
- `backend/core/domain/services/visual_index.py` (219 l.)
- `backend/core/domain/services/voice_cloning_service.py` (20 l.)
- `backend/core/domain/services/voice_ingestion_service.py` (156 l.)
- `backend/core/domain/services/xai_service.py` (280 l.)

## Depend de

- [[backend-adapters-persistence]]
- [[backend-api-animetix]]
- [[backend-api-animetix-models]]
- [[backend-api-animetix_project]]
- [[backend-core]]
- [[backend-core-domain]]
- [[backend-core-domain-entities]]
- [[backend-core-domain-services-akinetix]]
- [[backend-core-domain-services-neuro_symbolic]]
- [[backend-core-domain-services-rag]]
- [[backend-core-domain-services-rag-agents]]
- [[backend-core-domain-services-rag-processors]]
- [[backend-core-domain-services-swarm]]
- [[backend-core-ports]]
- [[backend-core-utils]]
- [[backend-scripts]]

## Utilise par

- [[backend-adapters-persistence]]
- [[backend-api-animetix]]
- [[backend-api-animetix-api]]
- [[backend-api-animetix-api-core]]
- [[backend-api-animetix-api-core-manga]]
- [[backend-api-animetix-api-games]]
- [[backend-api-animetix-api-labs]]
- [[backend-api-animetix-api-social]]
- [[backend-api-animetix-consumers]]
- [[backend-api-animetix-management-commands]]
- [[backend-api-animetix-models]]
- [[backend-core-domain-services-creative]]
- [[backend-core-domain-services-neuro_symbolic]]
- [[backend-core-domain-services-rag-agents]]
- [[backend-pipeline-evaluation]]
- [[backend-pipeline-mlops]]
- [[backend-scripts]]
