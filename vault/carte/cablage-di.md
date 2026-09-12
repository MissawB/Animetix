<!-- GENERE par scripts/vault/generate_map.py - ne pas editer a la main. Toute modification sera ecrasee a la prochaine generation. -->

# Cablage dependency_injector

## Services declares

| Chemin | Type | Cible |
| --- | --- | --- |
| `agentic.agentic_rag` | Singleton | `LazyClass('core.domain.services.agentic_rag_service', 'AgenticRAGService')` |
| `agentic.chronicler` | Singleton | `LazyClass('core.domain.services.rag.agents.chronicler', 'ChroniclerAgent')` |
| `agentic.community_partitioner` | Singleton | `LazyClass('pipeline.mlops.graph_community_partitioner', 'GraphCommunityPartit...` |
| `agentic.context_compressor` | Singleton | `LazyClass('core.domain.services.rag.agents', 'ContextCompressor')` |
| `agentic.critic` | Singleton | `LazyClass('core.domain.services.rag.agents', 'ResponseCritic')` |
| `agentic.debate_manager` | Singleton | `LazyClass('core.domain.services.rag.agents.debate_manager', 'DebateManager')` |
| `agentic.forge` | Singleton | `LazyClass('core.domain.services.rag.agents.forge', 'ForgeAgent')` |
| `agentic.graph_expert` | Singleton | `LazyClass('core.domain.services.rag.agents.graph_expert', 'GraphExpert')` |
| `agentic.guardrail_service` | Singleton | `LazyClass('core.domain.services.guardrail_service', 'GuardrailService')` |
| `agentic.judge` | Singleton | `LazyClass('core.domain.services.rag.agents', 'ResponseJudge')` |
| `agentic.librarian` | Singleton | `LazyClass('core.domain.services.rag.agents.librarian', 'LibrarianAgent')` |
| `agentic.llm_service` | Singleton | `LazyClass('core.domain.services.llm_service', 'LLMService')` |
| `agentic.memory_service` | Singleton | `LazyClass('core.domain.services.long_term_memory_service', 'LongTermMemorySer...` |
| `agentic.mlops_adapter_factory` | Factory | `LazyClass('adapters.mlops_adapter', 'MlopsAdapter')` |
| `agentic.planner` | Singleton | `LazyClass('core.domain.services.rag.agents', 'SearchPlanner')` |
| `agentic.rag_orchestrator` | Singleton | `LazyClass('core.domain.services.rag_orchestrator', 'RAGOrchestrator')` |
| `agentic.rag_processors` | Dict | `{RAGState.PLAN: providers.Singleton(LazyClass('core.domain.services.rag.proce...` |
| `agentic.rag_service` | Singleton | `LazyClass('core.domain.services.advanced_rag_service', 'AdvancedRAGService')` |
| `agentic.retrieval_evaluator` | Singleton | `LazyClass('core.domain.services.rag.agents', 'RetrievalEvaluator')` |
| `agentic.saga_agent` | Singleton | `LazyClass('core.domain.services.rag.agents.saga_agent', 'SagaAgent')` |
| `agentic.scout` | Singleton | `LazyClass('core.domain.services.rag.agents', 'ScoutAgent')` |
| `agentic.semantic_cache_service` | Singleton | `LazyClass('core.domain.services.semantic_cache_service', 'SemanticCacheService')` |
| `agentic.semantic_router` | Singleton | `LazyClass('core.domain.services.rag.agents', 'SemanticRouter')` |
| `agentic.synthesizer` | Singleton | `LazyClass('core.domain.services.rag.agents', 'ResponseSynthesizer')` |
| `agentic.video_rag_service` | Singleton | `LazyClass('core.domain.services.rag.video_rag_service', 'VideoRAGService')` |
| `agentic.xai_service` | Singleton | `LazyClass('core.domain.services.xai_service', 'XaiDiagnosticService')` |
| `core.achievement_listener` | Singleton | `LazyClass('core.domain.services.achievement_service', 'GameEventListener')` |
| `core.achievement_service` | Singleton | `LazyClass('core.domain.services.achievement_service', 'AchievementDomainServi...` |
| `core.akinetix_engine` | Singleton | `LazyClass('core.domain.services.akinetix_engine', 'AkinetixEngine')` |
| `core.akinetix_rl_env_service` | Singleton | `LazyClass('core.domain.services.akinetix_rl_service', 'AkinetixRLService')` |
| `core.akinetix_service` | Singleton | `LazyClass('core.domain.services.akinetix_service', 'AkinetixService')` |
| `core.alert_service` | Singleton | `LazyClass('core.domain.services.alert_service', 'AlertService')` |
| `core.animinator_service` | Singleton | `LazyClass('core.domain.services.animinator_service', 'AniminatorDomainService')` |
| `core.archetype_drift_service` | Singleton | `LazyClass('core.domain.services.archetype_drift_service', 'ArchetypeDriftServ...` |
| `core.autonomous_domain_synthesizer` | Singleton | `LazyClass('core.domain.services.domain_synthesizer', 'AutonomousDomainSynthes...` |
| `core.blind_test_service` | Singleton | `LazyClass('core.domain.services.blind_test_service', 'BlindTestDomainService')` |
| `core.catalog_service` | Singleton | `LazyClass('core.domain.services.catalog_service', 'CatalogService')` |
| `core.cfr_game_solver` | Singleton | `LazyClass('core.domain.services.cfr_game_solver', 'CFRGameSolver')` |
| `core.cinematic_volumetric_reconstruction_service` | Singleton | `LazyClass('core.domain.services.cinematic_volumetric_reconstruction_service',...` |
| `core.companion_service` | Singleton | `LazyClass('core.domain.services.companion_service', 'CompanionService')` |
| `core.complexity_analyser` | Singleton | `LazyClass('core.domain.services.complexity_analyser', 'ComplexityAnalyser')` |
| `core.counterfactual_simulator` | Singleton | `LazyClass('core.domain.services.counterfactual_simulator', 'CounterfactualCon...` |
| `core.cove_oracle_service` | Singleton | `LazyClass('core.domain.services.cove_oracle_service', 'CoveOracleService')` |
| `core.cover_test_service` | Singleton | `LazyClass('core.domain.services.cover_test_service', 'CoverTestDomainService')` |
| `core.dpo_feedback_loop` | Singleton | `LazyClass('core.domain.services.dpo_feedback_loop', 'DPOFeedbackLoop')` |
| `core.drift_service` | Singleton | `LazyClass('core.domain.services.drift_service', 'DriftService')` |
| `core.dspy_prompt_optimizer` | Singleton | `LazyClass('core.domain.services.dspy_prompt_optimizer', 'DSPyPromptOptimizer')` |
| `core.emoji_service` | Singleton | `LazyClass('core.domain.services.emoji_service', 'EmojiDomainService')` |
| `core.episodic_memory_compressor` | Singleton | `LazyClass('core.domain.services.episodic_memory_compressor', 'EpisodicMemoryC...` |
| `core.extension_catalog_service` | Singleton | `LazyClass('core.domain.services.extension_catalog_service', 'ExtensionCatalog...` |
| `core.extension_icon_service` | Singleton | `LazyClass('core.domain.services.extension_icon_service', 'ExtensionIconService')` |
| `core.feed_composer` | Factory | `LazyClass('core.domain.services.explore.feed_composer', 'FeedComposer')` |
| `core.fusion_service` | Singleton | `LazyClass('core.domain.services.creative.fusion_service', 'FusionDomainService')` |
| `core.game_service` | Singleton | `LazyClass('core.domain.services.game_service', 'GameService')` |
| `core.game_session_service_factory` | Factory | `LazyClass('core.domain.services.game_session_service', 'GameSessionService')` |
| `core.graph_builder` | Singleton | `LazyClass('core.domain.services.graph_construction_service', 'KnowledgeGraphC...` |
| `core.graph_healer_service` | Singleton | `LazyClass('core.domain.services.graph_healer_service', 'GraphHealerService')` |
| `core.health_dashboard_service` | Singleton | `LazyClass('core.domain.services.health_dashboard_service', 'HealthDashboardSe...` |
| `core.hierarchical_graph_rag_service` | Singleton | `LazyClass('core.domain.services.hierarchical_graph_rag', 'HierarchicalGraphRA...` |
| `core.liquid_neural_network` | Singleton | `LazyClass('core.domain.services.neuromorphic_lnn_service', 'LiquidNeuralNetwo...` |
| `core.manga_category_service` | Factory | `LazyClass('core.domain.services.manga_category_service', 'MangaCategoryService')` |
| `core.manga_flow_service` | Singleton | `LazyClass('core.domain.services.creative.manga_flow', 'MangaFlowService')` |
| `core.manga_progress_service` | Singleton | `LazyClass('core.domain.services.manga_progress_service', 'MangaProgressService')` |
| `core.manga_service` | Singleton | `LazyClass('core.domain.services.manga_service', 'MangaService')` |
| `core.manga_tracker_service` | Factory | `LazyClass('core.domain.services.manga_tracker_service', 'MangaTrackerService')` |
| `core.model_distillation_pipeline` | Singleton | `LazyClass('core.domain.services.distillation_pipeline', 'ModelDistillationPip...` |
| `core.multiverse_service` | Factory | `LazyClass('core.domain.services.multiverse_service', 'MultiverseService')` |
| `core.native_speech_llm_service` | Singleton | `LazyClass('core.domain.services.spatial_audio_service', 'NativeSpeechLLMServi...` |
| `core.neuro_symbolic_service` | Singleton | `LazyClass('core.domain.services.neuro_symbolic_service', 'NeuroSymbolicService')` |
| `core.neuro_symbolic_user_profiler` | Singleton | `LazyClass('core.domain.services.neuro_symbolic_user_profiler', 'NeuroSymbolic...` |
| `core.orchestrator_agent_service` | Singleton | `LazyClass('core.domain.services.orchestrator_agent_service', 'OrchestratorAge...` |
| `core.paradox_service` | Singleton | `LazyClass('core.domain.services.paradox_service', 'ParadoxDomainService')` |
| `core.proximity_service` | Singleton | `LazyClass('core.domain.services.proximity.service', 'ProximityService')` |
| `core.quantum_cognitive_model` | Singleton | `LazyClass('core.domain.services.quantum_cognitive_service', 'QuantumCognitive...` |
| `core.ragas_eval_service` | Singleton | `LazyClass('core.domain.services.ragas_eval_service', 'RagasEvalService')` |
| `core.reasoning_agent` | Singleton | `LazyClass('core.domain.services.reasoning_agent_service', 'ReasoningAgentServ...` |
| `core.red_teaming_agent` | Singleton | `LazyClass('core.domain.services.guardrail_service', 'RedTeamingAgent')` |
| `core.self_evolving_compiler` | Singleton | `LazyClass('core.domain.services.self_evolving_compiler', 'SelfEvolvingCompiler')` |
| `core.self_play_debate_service` | Singleton | `LazyClass('core.domain.services.self_play_debate_service', 'SelfPlayDebateSer...` |
| `core.similarity_service` | Singleton | `LazyClass('core.domain.services.similarity_service', 'SimilarityService')` |
| `core.sketchix_scoring_service` | Singleton | `LazyClass('core.domain.services.sketchix_scoring', 'SketchixScoringService')` |
| `core.sota_benchmark_service` | Singleton | `LazyClass('core.domain.services.sota_benchmark_service', 'SOTABenchmarkService')` |
| `core.soundscape_service` | Singleton | `LazyClass('core.domain.services.creative.soundscape', 'SoundscapeGenerationSe...` |
| `core.source_activation_service` | Singleton | `LazyClass('core.domain.services.source_activation_service', 'SourceActivation...` |
| `core.source_count_service` | Singleton | `LazyClass('core.domain.services.source_count_service', 'SourceCountService')` |
| `core.source_discovery_service` | Singleton | `LazyClass('core.domain.services.source_discovery_service', 'SourceDiscoverySe...` |
| `core.spatial_computing_service` | Singleton | `LazyClass('core.domain.services.spatial_computing_service', 'SpatialComputing...` |
| `core.star_mlops_service` | Singleton | `LazyClass('core.domain.services.star_mlops_service', 'StarMLOpsDomainService')` |
| `core.star_reasoner_service` | Singleton | `LazyClass('core.domain.services.star_reasoner_service', 'StarReasonerService')` |
| `core.studio_transform_service` | Singleton | `LazyClass('core.domain.services.creative.studio_transform', 'StudioTransformS...` |
| `core.swarm_consensus_orchestrator` | Singleton | `LazyClass('core.domain.services.swarm_consensus', 'SwarmConsensusOrchestrator')` |
| `core.synaptic_plasticity_simulator` | Singleton | `LazyClass('core.domain.services.neuromorphic_plasticity_service', 'SynapticPl...` |
| `core.sync_service` | Singleton | `LazyClass('core.domain.services.media_sync_service', 'MediaSyncService')` |
| `core.synopsis_translator` | Singleton | `LazyClass('core.domain.services.synopsis_translator', 'SynopsisTranslator')` |
| `core.synthetic_promotion_service` | Singleton | `LazyClass('core.domain.services.synthetic_promotion_service', 'SyntheticDataP...` |
| `core.synthetic_validation_service` | Singleton | `LazyClass('core.domain.services.validation_gate', 'SyntheticValidationService')` |
| `core.tree_of_thoughts_service` | Singleton | `LazyClass('core.domain.services.tree_of_thoughts_service', 'TreeOfThoughtsSea...` |
| `core.video_quest_service` | Singleton | `LazyClass('core.domain.services.creative.video_quest', 'VideoQuestService')` |
| `core.vision_quest_service` | Singleton | `LazyClass('core.domain.services.vision_quest_service', 'VisionQuestDomainServ...` |
| `core.vision_service` | Singleton | `LazyClass('core.domain.services.advanced_vision_service', 'AdvancedVisionServ...` |
| `core.visual_index_service` | Singleton | `LazyClass('core.domain.services.visual_index', 'VisualIndexService')` |
| `core.visual_novel_service` | Singleton | `LazyClass('core.domain.services.creative.visual_novel_service', 'VisualNovelS...` |
| `core.voice_cloning_service` | Singleton | `LazyClass('core.domain.services.voice_cloning_service', 'VoiceCloningService')` |
| `core.voice_ingestion_service` | Singleton | `LazyClass('core.domain.services.voice_ingestion_service', 'VoiceIngestionServ...` |
| `core.vs_battle_service` | Singleton | `LazyClass('core.domain.services.creative.vs_battle_service', 'VsBattleService')` |
| `core.world_boss_quiz_service` | Singleton | `LazyClass('core.domain.services.world_boss.service', 'WorldBossQuizService')` |
| `core.xai_service` | Singleton | `LazyClass('core.domain.services.xai_service', 'XaiDiagnosticService')` |
| `inference.brain_api_adapter` | Singleton | `LazyClass('adapters.inference.brain_api_adapter', 'BrainAPIAdapter')` |
| `inference.brain_guardrail_adapter` | Singleton | `LazyClass('adapters.inference.brain_api_adapter', 'BrainAPIAdapter')` |
| `inference.compact_reasoning_adapter` | Singleton | `LazyClass('adapters.inference.compact_reasoning_adapter', 'CompactReasoningAd...` |
| `inference.diffusers_adapter` | Singleton | `LazyClass('adapters.inference.diffusers_adapter', 'DiffusersAdapter')` |
| `inference.google_genai_adapter` | Singleton | `LazyClass('adapters.inference.google_genai_adapter', 'GoogleGenAIAdapter')` |
| `inference.inference_engine` | Singleton | `LazyClass('adapters.inference.fallback_adapter', 'FallbackInferenceAdapter')` |
| `inference.local_guardrail_adapter` | Singleton | `LazyClass('adapters.inference.local_guardrail_adapter', 'LocalGuardrailAdapter')` |
| `inference.local_text_adapter` | Singleton | `LazyClass('adapters.inference.local_text_adapter', 'LocalTextAdapter')` |
| `inference.prompt_classifier` | Singleton | `LazyClass('adapters.inference.char_ngram_prompt_classifier', 'CharNgramPrompt...` |
| `inference.unified_inference_adapter` | Singleton | `LazyClass('adapters.inference.unified_inference_adapter', 'UnifiedInferenceAd...` |
| `infrastructure.cache_port` | Singleton | `'adapters.infrastructure.django_cache_adapter.DjangoCacheAdapter'` |
| `infrastructure.config_port` | Singleton | `'adapters.infrastructure.django_config_adapter.DjangoConfigAdapter'` |
| `infrastructure.notification_port` | Singleton | `'adapters.infrastructure.django_notification_adapter.DjangoNotificationAdapter'` |
| `infrastructure.obs_service` | Singleton | `'core.domain.services.observability_service.ObservabilityService'` |
| `infrastructure.pricing_service` | Singleton | `'core.domain.services.pricing_service.PricingService'` |
| `infrastructure.prompt_manager` | Singleton | `'core.domain.services.prompt_manager.PromptManager'` |
| `infrastructure.translation_service` | Singleton | `'core.domain.services.translation_service.TranslationService'` |
| `infrastructure.usage_port` | Factory | `'adapters.persistence.django_usage_adapter.DjangoUsageAdapter'` |
| `infrastructure.user_context_port` | Singleton | `'adapters.infrastructure.middleware_user_context_adapter.MiddlewareUserContex...` |
| `infrastructure.web_search` | Singleton | `'adapters.persistence.web_search_adapter.UnifiedWebSearchAdapter'` |
| `persistence.anilist_adapter` | Singleton | `LazyClass('adapters.trackers.anilist_adapter', 'AniListAdapter')` |
| `persistence.colbert_adapter` | Singleton | `LazyClass('adapters.persistence.colbert_adapter', 'LateInteractionColBERTAdap...` |
| `persistence.django_repository` | Callable | `lambda repo: repo.django` |
| `persistence.eval_adapter` | Singleton | `LazyClass('adapters.persistence.django_eval_adapter', 'DjangoEvalAdapter')` |
| `persistence.fandom_adapter` | Singleton | `LazyClass('adapters.persistence.fandom_adapter', 'FandomAdapter')` |
| `persistence.feature_store_adapter` | Singleton | `LazyClass('adapters.persistence.feature_store_adapter', 'FeatureStoreAdapter')` |
| `persistence.feedback_adapter` | Singleton | `LazyClass('adapters.persistence.django_feedback_adapter', 'DjangoFeedbackAdap...` |
| `persistence.gold_dataset_adapter` | Singleton | `LazyClass('adapters.persistence.django_gold_dataset_adapter', 'DjangoGoldData...` |
| `persistence.graph_persistence_port` | Singleton | `LazyClass('adapters.persistence.neo4j_graph_adapter', 'Neo4jGraphAdapter')` |
| `persistence.manga_category_repository_adapter` | Singleton | `LazyClass('adapters.persistence.django_manga_category_repository_adapter', 'D...` |
| `persistence.manga_progress_repository_adapter` | Singleton | `LazyClass('adapters.persistence.django_manga_progress_repository_adapter', 'D...` |
| `persistence.manga_repository_adapter` | Singleton | `LazyClass('adapters.persistence.django_manga_repository_adapter', 'DjangoMang...` |
| `persistence.myanimelist_adapter` | Singleton | `LazyClass('adapters.trackers.myanimelist_adapter', 'MyAnimeListAdapter')` |
| `persistence.repository` | Singleton | `LazyClass('adapters.persistence.unified_repository_adapter', 'UnifiedReposito...` |
| `persistence.safety_adapter` | Singleton | `LazyClass('adapters.persistence.django_safety_adapter', 'DjangoSafetyAdapter')` |
| `persistence.semantic_cache_adapter` | Singleton | `LazyClass('adapters.persistence.django_semantic_cache_adapter', 'DjangoSemant...` |
| `persistence.session_state_adapter_factory` | Factory | `LazyClass('adapters.persistence.session_state_adapter', 'DjangoSessionStateAd...` |
| `persistence.suwayomi_adapter` | Singleton | `LazyClass('adapters.persistence.suwayomi_adapter', 'SuwayomiAdapter')` |
| `persistence.suwayomi_lifecycle` | Singleton | `_lifecycle_class()` |
| `persistence.tracker_repository_adapter` | Singleton | `LazyClass('adapters.persistence.django_tracker_repository_adapter', 'DjangoTr...` |
| `persistence.vector_store` | Singleton | `'adapters.persistence.pg_vector_store_adapter.PgVectorStoreAdapter'` |
| `persistence.voice_profile_adapter` | Singleton | `LazyClass('adapters.persistence.django_voice_profile_adapter', 'DjangoVoicePr...` |

## Sites d'injection

| Fichier | Service injecte |
| --- | --- |
| `backend/api/animetix/api/cognition.py` | `core.archetype_drift_service` |
| `backend/api/animetix/api/cognition.py` | `core.cfr_game_solver` |
| `backend/api/animetix/api/cognition.py` | `core.counterfactual_simulator` |
| `backend/api/animetix/api/cognition.py` | `core.cove_oracle_service` |
| `backend/api/animetix/api/cognition.py` | `core.neuro_symbolic_user_profiler` |
| `backend/api/animetix/api/cognition.py` | `core.self_play_debate_service` |
| `backend/api/animetix/api/cognition.py` | `persistence.feedback_adapter` |
| `backend/api/animetix/api/companion.py` | `core.companion_service` |
| `backend/api/animetix/api/companion.py` | `core.guardrail_service` |
| `backend/api/animetix/api/companion.py` | `infrastructure.usage_port` |
| `backend/api/animetix/api/core/config.py` | `core.drift_service` |
| `backend/api/animetix/api/core/config.py` | `core.sota_benchmark_service` |
| `backend/api/animetix/api/core/manga/categories.py` | `core.manga_category_service` |
| `backend/api/animetix/api/core/manga/chapters.py` | `core.manga_service` |
| `backend/api/animetix/api/core/manga/favorites.py` | `core.manga_service` |
| `backend/api/animetix/api/core/manga/favorites.py` | `persistence.suwayomi_adapter` |
| `backend/api/animetix/api/core/manga/progress.py` | `core.manga_progress_service` |
| `backend/api/animetix/api/core/manga/source_bindings.py` | `core.extension_icon_service` |
| `backend/api/animetix/api/core/manga/source_bindings.py` | `core.source_activation_service` |
| `backend/api/animetix/api/core/manga/source_bindings.py` | `core.source_count_service` |
| `backend/api/animetix/api/core/manga/source_bindings.py` | `core.source_discovery_service` |
| `backend/api/animetix/api/core/manga/trackers.py` | `core.manga_tracker_service` |
| `backend/api/animetix/api/core/media.py` | `core.catalog_service` |
| `backend/api/animetix/api/core/media.py` | `core.guardrail_service` |
| `backend/api/animetix/api/core/media.py` | `core.visual_index_service` |
| `backend/api/animetix/api/core/media.py` | `infrastructure.usage_port` |
| `backend/api/animetix/api/core/suwayomi.py` | `core.extension_catalog_service` |
| `backend/api/animetix/api/core/suwayomi.py` | `core.manga_service` |
| `backend/api/animetix/api/core/suwayomi.py` | `persistence.suwayomi_adapter` |
| `backend/api/animetix/api/developer.py` | `agentic.agentic_rag` |
| `backend/api/animetix/api/explore.py` | `core.feed_composer` |
| `backend/api/animetix/api/forge_vn.py` | `core.guardrail_service` |
| `backend/api/animetix/api/forge_vn.py` | `core.visual_novel_service` |
| `backend/api/animetix/api/forge_vn.py` | `infrastructure.usage_port` |
| `backend/api/animetix/api/games/akinetix.py` | `core.akinetix_service` |
| `backend/api/animetix/api/games/akinetix.py` | `core.catalog_service` |
| `backend/api/animetix/api/games/akinetix_rl.py` | `core.akinetix_service` |
| `backend/api/animetix/api/games/akinetix_rl.py` | `core.catalog_service` |
| `backend/api/animetix/api/games/akinetix_rl.py` | `infrastructure.usage_port` |
| `backend/api/animetix/api/games/animinator.py` | `core.animinator_service` |
| `backend/api/animetix/api/games/animinator.py` | `core.catalog_service` |
| `backend/api/animetix/api/games/archetypist.py` | `core.catalog_service` |
| `backend/api/animetix/api/games/archetypist.py` | `core.guardrail_service` |
| `backend/api/animetix/api/games/archetypist.py` | `infrastructure.usage_port` |
| `backend/api/animetix/api/games/blindtest.py` | `core.blind_test_service` |
| `backend/api/animetix/api/games/blindtest.py` | `core.catalog_service` |
| `backend/api/animetix/api/games/blindtest.py` | `core.game_service` |
| `backend/api/animetix/api/games/classic.py` | `core.catalog_service` |
| `backend/api/animetix/api/games/classic.py` | `core.game_service` |
| `backend/api/animetix/api/games/classic.py` | `core.proximity_service` |
| `backend/api/animetix/api/games/covertest.py` | `core.catalog_service` |
| `backend/api/animetix/api/games/covertest.py` | `core.cover_test_service` |
| `backend/api/animetix/api/games/covertest.py` | `core.game_service` |
| `backend/api/animetix/api/games/duel.py` | `core.catalog_service` |
| `backend/api/animetix/api/games/emoji.py` | `core.catalog_service` |
| `backend/api/animetix/api/games/emoji.py` | `core.emoji_service` |
| `backend/api/animetix/api/games/emoji.py` | `core.game_service` |
| `backend/api/animetix/api/games/paradox.py` | `core.catalog_service` |
| `backend/api/animetix/api/games/paradox.py` | `core.paradox_service` |
| `backend/api/animetix/api/games/paradox.py` | `infrastructure.usage_port` |
| `backend/api/animetix/api/games/quiz_who.py` | `core.akinetix_service` |
| `backend/api/animetix/api/games/quiz_who.py` | `core.catalog_service` |
| `backend/api/animetix/api/games/sketchix.py` | `core.sketchix_scoring_service` |
| `backend/api/animetix/api/games/sketchix.py` | `infrastructure.usage_port` |
| `backend/api/animetix/api/games/vision.py` | `core.catalog_service` |
| `backend/api/animetix/api/games/vision.py` | `core.guardrail_service` |
| `backend/api/animetix/api/games/vision.py` | `core.vision_service` |
| `backend/api/animetix/api/games/vision.py` | `infrastructure.usage_port` |
| `backend/api/animetix/api/games/vs_battle.py` | `core.vs_battle_service` |
| `backend/api/animetix/api/games/vs_battle.py` | `infrastructure.usage_port` |
| `backend/api/animetix/api/games/world_boss.py` | `core.world_boss_quiz_service` |
| `backend/api/animetix/api/graph.py` | `core.graph_healer_service` |
| `backend/api/animetix/api/labs/admin_tools.py` | `inference.inference_engine` |
| `backend/api/animetix/api/labs/audio.py` | `core.native_speech_llm_service` |
| `backend/api/animetix/api/labs/audio.py` | `core.soundscape_service` |
| `backend/api/animetix/api/labs/audio.py` | `core.voice_cloning_service` |
| `backend/api/animetix/api/labs/audio.py` | `core.voice_ingestion_service` |
| `backend/api/animetix/api/labs/availability.py` | `inference.inference_engine` |
| `backend/api/animetix/api/labs/manga.py` | `core.manga_flow_service` |
| `backend/api/animetix/api/labs/manga.py` | `inference.inference_engine` |
| `backend/api/animetix/api/labs/singularity.py` | `agentic.llm_service` |
| `backend/api/animetix/api/labs/singularity.py` | `core.archetype_drift_service` |
| `backend/api/animetix/api/labs/singularity.py` | `core.liquid_neural_network` |
| `backend/api/animetix/api/labs/singularity.py` | `core.quantum_cognitive_model` |
| `backend/api/animetix/api/labs/singularity.py` | `core.self_evolving_compiler` |
| `backend/api/animetix/api/labs/singularity.py` | `core.tree_of_thoughts_service` |
| `backend/api/animetix/api/labs/singularity.py` | `core.xai_service` |
| `backend/api/animetix/api/labs/singularity.py` | `inference.inference_engine` |
| `backend/api/animetix/api/labs/spatial.py` | `core.spatial_computing_service` |
| `backend/api/animetix/api/labs/video.py` | `agentic.video_rag_service` |
| `backend/api/animetix/api/labs/video.py` | `core.studio_transform_service` |
| `backend/api/animetix/api/labs/video.py` | `infrastructure.usage_port` |
| `backend/api/animetix/api/mlops.py` | `agentic.mlops_adapter_factory` |
| `backend/api/animetix/api/mlops.py` | `core.dpo_feedback_loop` |
| `backend/api/animetix/api/mlops.py` | `core.dspy_prompt_optimizer` |
| `backend/api/animetix/api/mlops.py` | `core.sota_benchmark_service` |
| `backend/api/animetix/api/mlops.py` | `inference.inference_engine` |
| `backend/api/animetix/api/mlops.py` | `inference.unified_inference_adapter` |
| `backend/api/animetix/api/mlops.py` | `persistence.eval_adapter` |
| `backend/api/animetix/api/mlops.py` | `persistence.repository` |
| `backend/api/animetix/api/monitoring.py` | `core.health_dashboard_service` |
| `backend/api/animetix/api/multiverse.py` | `core.multiverse_service` |
| `backend/api/animetix/api/observability.py` | `core.archetype_drift_service` |
| `backend/api/animetix/api/observability.py` | `core.guardrail_service` |
| `backend/api/animetix/api/social/profile_usage.py` | `infrastructure.usage_port` |
| `backend/api/animetix/api/streams.py` | `agentic.agentic_rag` |
| `backend/api/animetix/api/streams.py` | `core.animinator_service` |
| `backend/api/animetix/api/streams.py` | `core.catalog_service` |
| `backend/api/animetix/api/streams.py` | `core.emoji_service` |
| `backend/api/animetix/api/streams.py` | `core.paradox_service` |
| `backend/api/animetix/api/streams.py` | `core.tree_of_thoughts_service` |
| `backend/api/animetix/middleware.py` | `core.archetype_drift_service` |
