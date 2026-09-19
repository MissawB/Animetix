import os

from dependency_injector import containers, providers

from .lazy import LazyClass


class CoreServicesContainer(containers.DeclarativeContainer):
    infrastructure = providers.DependenciesContainer()
    persistence = providers.DependenciesContainer()
    inference = providers.DependenciesContainer()
    agentic = providers.DependenciesContainer()

    reasoning_agent = providers.Singleton(
        LazyClass(
            "core.domain.services.reasoning_agent_service", "ReasoningAgentService"
        ),
        inference_engine=inference.inference_engine,
        prompt_manager=infrastructure.prompt_manager,
        search_service=agentic.rag_service,
        graph_manager=persistence.graph_persistence_port,
        agent_bus=providers.Singleton(
            LazyClass("core.domain.services.multi_agent_bus", "MultiAgentBus"),
            redis_url=os.getenv("REDIS_URL"),
        ),
    )

    sync_service = providers.Singleton(
        LazyClass("core.domain.services.media_sync_service", "MediaSyncService"),
        sync_adapter=providers.Factory(
            LazyClass(
                "adapters.persistence.pipeline_sync_adapter", "PipelineSyncAdapter"
            ),
            brain_api_url=os.getenv("BRAIN_API_URL", ""),
        ),
        repository=persistence.repository,
    )

    vision_service = providers.Singleton(
        LazyClass(
            "core.domain.services.advanced_vision_service", "AdvancedVisionService"
        ),
        inference_engine=inference.inference_engine,
    )

    # Lit `SyntheticUniverse` en base depuis le 2026-09-12 : plus de Neo4j.
    multiverse_service = providers.Factory(
        LazyClass("core.domain.services.multiverse_service", "MultiverseService"),
    )

    graph_builder = providers.Singleton(
        LazyClass(
            "core.domain.services.graph_construction_service",
            "KnowledgeGraphConstructionService",
        ),
        inference_engine=inference.inference_engine,
        prompt_manager=infrastructure.prompt_manager,
    )

    graph_healer_service = providers.Singleton(
        LazyClass("core.domain.services.graph_healer_service", "GraphHealerService"),
        neo4j_manager=persistence.graph_persistence_port,
        construction_service=graph_builder,
        repository=persistence.repository,
        inference_engine=inference.inference_engine,
    )

    vision_quest_service = providers.Singleton(
        LazyClass(
            "core.domain.services.vision_quest_service", "VisionQuestDomainService"
        ),
        inference_engine=inference.vision_transformers_adapter,
        vision_service=vision_service,
    )

    emoji_service = providers.Singleton(
        LazyClass("core.domain.services.emoji_service", "EmojiDomainService"),
        llm_service=agentic.llm_service,
    )

    neuro_symbolic_service = providers.Singleton(
        LazyClass(
            "core.domain.services.neuro_symbolic_service", "NeuroSymbolicService"
        ),
        inference_engine=inference.inference_engine,
        prompt_manager=infrastructure.prompt_manager,
    )

    paradox_service = providers.Singleton(
        LazyClass("core.domain.services.paradox_service", "ParadoxDomainService"),
        llm_service=agentic.llm_service,
        neuro_symbolic_service=neuro_symbolic_service,
    )

    animinator_service = providers.Singleton(
        LazyClass("core.domain.services.animinator_service", "AniminatorDomainService"),
        llm_service=agentic.llm_service,
    )

    companion_service = providers.Singleton(
        LazyClass("core.domain.services.companion_service", "CompanionService"),
        llm_service=agentic.llm_service,
        prompt_manager=infrastructure.prompt_manager,
        memory_service=agentic.memory_service,
    )

    blind_test_service = providers.Singleton(
        LazyClass("core.domain.services.blind_test_service", "BlindTestDomainService"),
        repository=persistence.repository,
    )

    cover_test_service = providers.Singleton(
        LazyClass("core.domain.services.cover_test_service", "CoverTestDomainService"),
        repository=persistence.repository,
    )

    achievement_service = providers.Singleton(
        LazyClass(
            "core.domain.services.achievement_service", "AchievementDomainService"
        ),
        port=providers.Factory(
            LazyClass(
                "adapters.persistence.django_achievement_adapter",
                "DjangoAchievementAdapter",
            )
        ),
        notification_port=infrastructure.notification_port,
    )

    achievement_listener = providers.Singleton(
        LazyClass("core.domain.services.achievement_service", "GameEventListener"),
        achievement_service=achievement_service,
    )

    catalog_service = providers.Singleton(
        LazyClass("core.domain.services.catalog_service", "CatalogService"),
        repository=persistence.repository,
        sql_repository=persistence.django_repository,
        cache_service=providers.Object(
            __import__("django.core.cache", fromlist=["cache"]).cache
        ),
    )

    synopsis_translator = providers.Singleton(
        LazyClass("core.domain.services.synopsis_translator", "SynopsisTranslator"),
    )

    feed_composer = providers.Factory(
        LazyClass("core.domain.services.explore.feed_composer", "FeedComposer"),
        catalog_service=catalog_service,
        graph_port=persistence.graph_persistence_port,
    )

    similarity_service = providers.Singleton(
        LazyClass("core.domain.services.similarity_service", "SimilarityService"),
        repository=persistence.repository,
    )

    proximity_service = providers.Singleton(
        LazyClass("core.domain.services.proximity.service", "ProximityService"),
        catalog_service=catalog_service,
    )

    cfr_game_solver = providers.Singleton(
        LazyClass("core.domain.services.cfr_game_solver", "CFRGameSolver"),
        num_actions=4,
    )

    akinetix_engine = providers.Singleton(
        LazyClass("core.domain.services.akinetix_engine", "AkinetixEngine"),
        catalog_service=catalog_service,
    )

    akinetix_service = providers.Singleton(
        LazyClass("core.domain.services.akinetix_service", "AkinetixService"),
        catalog_service=catalog_service,
        engine=akinetix_engine,
    )

    world_boss_quiz_service = providers.Singleton(
        LazyClass("core.domain.services.world_boss.service", "WorldBossQuizService"),
        catalog_service=catalog_service,
    )

    game_service = providers.Singleton(
        LazyClass("core.domain.services.game_service", "GameService"),
        repository=persistence.repository,
        catalog_service=catalog_service,
        similarity_service=providers.Factory(
            LazyClass("core.domain.services.similarity_service", "SimilarityService"),
            repository=persistence.repository,
        ),
        undercover_service=providers.Factory(
            LazyClass("core.domain.services.undercover_service", "UndercoverService"),
            catalog_service=catalog_service,
            similarity_service=providers.Factory(
                LazyClass(
                    "core.domain.services.similarity_service", "SimilarityService"
                ),
                repository=persistence.repository,
            ),
        ),
    )

    game_session_service_factory = providers.Factory(
        LazyClass("core.domain.services.game_session_service", "GameSessionService")
    )

    video_quest_service = providers.Singleton(
        LazyClass("core.domain.services.creative.video_quest", "VideoQuestService"),
        inference_engine=inference.inference_engine,
        prompt_manager=infrastructure.prompt_manager,
    )

    visual_novel_service = providers.Singleton(
        LazyClass(
            "core.domain.services.creative.visual_novel_service", "VisualNovelService"
        ),
        llm_service=agentic.llm_service,
        repository=persistence.repository,
    )

    studio_transform_service = providers.Singleton(
        LazyClass(
            "core.domain.services.creative.studio_transform", "StudioTransformService"
        ),
        # La chaîne de repli (brain GPU), pas `inference.diffusers_adapter` :
        # ce dernier est la diffusion LOCALE du conteneur web, sans GPU —
        # FateZero rendait « CUDA GPU is not available » en 7 s en prod
        # (2026-09-18 et 19) sans jamais atteindre le brain.
        inference_engine=inference.inference_engine,
        prompt_manager=infrastructure.prompt_manager,
    )

    manga_flow_service = providers.Singleton(
        LazyClass("core.domain.services.creative.manga_flow", "MangaFlowService"),
        inference_engine=inference.inference_engine,
        llm_service=agentic.llm_service,
        prompt_manager=infrastructure.prompt_manager,
    )

    soundscape_service = providers.Singleton(
        LazyClass(
            "core.domain.services.creative.soundscape", "SoundscapeGenerationService"
        ),
        inference_engine=inference.inference_engine,
        video_service=video_quest_service,
        prompt_manager=infrastructure.prompt_manager,
    )

    # Défini dans le conteneur `agentic` (cf. dépendance circulaire core ↔ agentic).
    # Alias rétro-compatible : `Container.core.guardrail_service` reste valide.
    guardrail_service = agentic.guardrail_service

    red_teaming_agent = providers.Singleton(
        LazyClass("core.domain.services.guardrail_service", "RedTeamingAgent"),
        inference_engine=inference.inference_engine,
        prompt_manager=infrastructure.prompt_manager,
    )

    akinetix_rl_env_service = providers.Singleton(
        LazyClass("core.domain.services.akinetix_rl_service", "AkinetixRLService"),
        catalog_service=catalog_service,
    )

    self_play_debate_service = providers.Singleton(
        LazyClass(
            "core.domain.services.self_play_debate_service", "SelfPlayDebateService"
        ),
        llm_service=agentic.llm_service,
        neo4j_manager=persistence.graph_persistence_port,
    )

    ragas_eval_service = providers.Singleton(
        LazyClass("core.domain.services.ragas_eval_service", "RagasEvalService"),
        judge_engine=inference.inference_engine,
        eval_port=persistence.eval_adapter,
        gold_port=persistence.gold_dataset_adapter,
    )

    orchestrator_agent_service = providers.Singleton(
        LazyClass(
            "core.domain.services.orchestrator_agent_service",
            "OrchestratorAgentService",
        ),
        llm_service=agentic.llm_service,
        prompt_manager=infrastructure.prompt_manager,
    )

    # Deux ports de persistance, volontairement : `search_by_vector` n'existe que
    # sur `vector_store` (VectorStorePort), `upsert_items` n'existe que sur
    # `repository` (RepositoryPort). Câbler un seul des deux = AttributeError en
    # production sur la moitié des opérations. `tests/core/test_visual_index_service.py`
    # vérifie ce câblage contre les VRAIES classes.
    visual_index_service = providers.Singleton(
        LazyClass("core.domain.services.visual_index", "VisualIndexService"),
        inference_engine=inference.inference_engine,
        repository=persistence.repository,
        vector_store=persistence.vector_store,
    )

    # Sketchix : LECTURE seule sur le vector store (get_vector, search_by_vector).
    sketchix_scoring_service = providers.Singleton(
        LazyClass("core.domain.services.sketchix_scoring", "SketchixScoringService"),
        inference_engine=inference.inference_engine,
        vector_store=persistence.vector_store,
    )

    # `SpatialComputingService` appelle `estimate_depth` puis `generate_3d_scene`
    # sur son `inference_engine`. On lui passait `vision_service`
    # (`AdvancedVisionService`), qui n'a ni l'une ni l'autre, ni de
    # `__getattr__` : c'est le port d'inférence qu'il lui faut.
    spatial_computing_service = providers.Singleton(
        LazyClass(
            "core.domain.services.spatial_computing_service", "SpatialComputingService"
        ),
        inference_engine=inference.inference_engine,
    )

    # Même défaut que ci-dessus : ce service appelle `estimate_depth` /
    # `generate_3d_scene`, et son constructeur résout `inference_engine or
    # vision_service`. Ne lui passer que `vision_service` ne levait rien à la
    # construction — la panne n'arrivait qu'au premier appel.
    cinematic_volumetric_reconstruction_service = providers.Singleton(
        LazyClass(
            "core.domain.services.cinematic_volumetric_reconstruction_service",
            "CinematicVolumetricReconstructionService",
        ),
        inference_engine=inference.inference_engine,
    )

    liquid_neural_network = providers.Singleton(
        LazyClass(
            "core.domain.services.neuromorphic_lnn_service",
            "LiquidNeuralNetworkService",
        ),
        state_dimension=4,
        input_dimension=2,
    )

    # Ce provider a longtemps pointé sur un homonyme défini dans
    # `spatial_audio_service`, qui n'exposait que `generate_character_voice`,
    # alors que ses DEUX consommateurs (`VoiceCloningLabView` et le consumer
    # `speech_to_speech_live`) appellent `.clone(...)` : toute requête levait.
    # La classe servie ici est la bonne — sa signature
    # `(reference_audio, target_text, pitch, model, index_rate)` est exactement
    # celle des 5 arguments positionnels passés par le consumer. L'homonyme a
    # été supprimé le 2026-08-10 ; ne pas en réintroduire.
    voice_cloning_service = providers.Singleton(
        LazyClass("core.domain.services.voice_cloning_service", "VoiceCloningService"),
        inference_port=inference.inference_engine,
    )

    native_speech_llm_service = providers.Singleton(
        LazyClass(
            "core.domain.services.spatial_audio_service", "NativeSpeechLLMService"
        ),
        inference_engine=inference.inference_engine,
    )

    # Le graphe est branché depuis le 2026-09-17 : `sync_media_to_graph` y écrit
    # auteurs et studios, la seule requête que CoVe lui pose (le réseau d'un
    # créateur). Avant, le service tournait sans `neo4j_manager` — chaque
    # sous-question était reposée au modèle seul et `context_found` ne pouvait
    # jamais être vrai. Sonde échouée = `graph_degraded`, jamais de 500.
    cove_oracle_service = providers.Singleton(
        LazyClass("core.domain.services.cove_oracle_service", "CoveOracleService"),
        inference_engine=inference.inference_engine,
        prompt_manager=infrastructure.prompt_manager,
        neo4j_manager=persistence.graph_persistence_port,
    )

    star_reasoner_service = providers.Singleton(
        LazyClass("core.domain.services.star_reasoner_service", "StarReasonerService"),
        llm_service=agentic.llm_service,
        prompt_manager=infrastructure.prompt_manager,
        gold_dataset_port=persistence.gold_dataset_adapter,
    )

    tree_of_thoughts_service = providers.Singleton(
        LazyClass(
            "core.domain.services.tree_of_thoughts_service",
            "TreeOfThoughtsSearchService",
        ),
        inference_engine=inference.inference_engine,
        prompt_manager=infrastructure.prompt_manager,
    )

    episodic_memory_compressor = providers.Singleton(
        LazyClass(
            "core.domain.services.episodic_memory_compressor",
            "EpisodicMemoryCompressor",
        ),
        vector_store=persistence.repository,
        inference_engine=inference.inference_engine,
        neo4j_manager=persistence.graph_persistence_port,
    )

    neuro_symbolic_user_profiler = providers.Singleton(
        LazyClass(
            "core.domain.services.neuro_symbolic_user_profiler",
            "NeuroSymbolicUserProfiler",
        ),
        feedback_adapter=persistence.feedback_adapter,
    )

    dspy_prompt_optimizer = providers.Singleton(
        LazyClass("core.domain.services.dspy_prompt_optimizer", "DSPyPromptOptimizer"),
        inference_engine=inference.inference_engine,
    )

    swarm_consensus_orchestrator = providers.Singleton(
        LazyClass("core.domain.services.swarm_consensus", "SwarmConsensusOrchestrator"),
        agent_names=[
            "Expert Visuel",
            "Expert Sonore",
            "Expert Lore",
            "Expert Combat",
            "Expert Émotion",
            "Historien Otaku",
            "Avocat du Diable",
        ],
        inference_engine=inference.inference_engine,
    )

    counterfactual_simulator = providers.Singleton(
        LazyClass(
            "core.domain.services.counterfactual_simulator",
            "CounterfactualConversationSimulator",
        ),
        inference_engine=inference.inference_engine,
    )

    self_evolving_compiler = providers.Singleton(
        LazyClass("core.domain.services.self_evolving_compiler", "SelfEvolvingCompiler")
    )

    autonomous_domain_synthesizer = providers.Singleton(
        LazyClass(
            "core.domain.services.domain_synthesizer", "AutonomousDomainSynthesizer"
        ),
        inference_engine=inference.inference_engine,
        neo4j_manager=persistence.graph_persistence_port,
        gold_dataset_port=persistence.gold_dataset_adapter,
    )

    model_distillation_pipeline = providers.Singleton(
        LazyClass(
            "core.domain.services.distillation_pipeline", "ModelDistillationPipeline"
        ),
        teacher_engine=inference.inference_engine,
        prompt_manager=infrastructure.prompt_manager,
        gold_dataset_port=persistence.gold_dataset_adapter,
    )

    star_mlops_service = providers.Singleton(
        LazyClass("core.domain.services.star_mlops_service", "StarMLOpsDomainService"),
        prompt_manager=infrastructure.prompt_manager,
        gold_dataset_port=persistence.gold_dataset_adapter,
        eval_service=ragas_eval_service,
    )

    synthetic_promotion_service = providers.Singleton(
        LazyClass(
            "core.domain.services.synthetic_promotion_service",
            "SyntheticDataPromotionService",
        ),
        gold_dataset_port=persistence.gold_dataset_adapter,
        domain_synthesizer=autonomous_domain_synthesizer,
        star_mlops_service=star_mlops_service,
    )

    drift_service = providers.Singleton(
        LazyClass("core.domain.services.drift_service", "DriftService"),
        vector_store=persistence.vector_store,
        config_port=infrastructure.config_port,
    )

    archetype_drift_service = providers.Singleton(
        LazyClass(
            "core.domain.services.archetype_drift_service", "ArchetypeDriftService"
        ),
        feedback_port=persistence.feedback_adapter,
        memory_service=agentic.memory_service,
        repository=persistence.repository,
    )

    alert_service = providers.Singleton(
        LazyClass("core.domain.services.alert_service", "AlertService"),
        notification_port=infrastructure.notification_port,
        drift_service=drift_service,
        observability_service=infrastructure.obs_service,
    )

    dpo_feedback_loop = providers.Singleton(
        LazyClass("core.domain.services.dpo_feedback_loop", "DPOFeedbackLoop"),
        prompt_manager=infrastructure.prompt_manager,
        feedback_port=persistence.feedback_adapter,
        llm_service=agentic.llm_service,
    )

    fusion_service = providers.Singleton(
        LazyClass(
            "core.domain.services.creative.fusion_service", "FusionDomainService"
        ),
        inference_engine=inference.inference_engine,
        prompt_manager=infrastructure.prompt_manager,
    )

    vs_battle_service = providers.Singleton(
        LazyClass("core.domain.services.creative.vs_battle_service", "VsBattleService"),
        fandom_port=persistence.fandom_adapter,
        inference_engine=inference.inference_engine,
        prompt_manager=infrastructure.prompt_manager,
        web_search_port=infrastructure.web_search,
    )

    health_dashboard_service = providers.Singleton(
        LazyClass(
            "core.domain.services.health_dashboard_service", "HealthDashboardService"
        ),
        usage_port=infrastructure.usage_port,
        inference_engine=inference.inference_engine,
        graph_port=persistence.graph_persistence_port,
        cache_port=infrastructure.cache_port,
    )

    quantum_cognitive_model = providers.Singleton(
        LazyClass(
            "core.domain.services.quantum_cognitive_service", "QuantumCognitiveService"
        ),
        dimension=4,
    )

    synaptic_plasticity_simulator = providers.Singleton(
        LazyClass(
            "core.domain.services.neuromorphic_plasticity_service",
            "SynapticPlasticityService",
        ),
        num_concepts=10,
        checkpoint_path=os.path.join(
            os.getcwd(), "data", "artifacts", "synaptic_state.json"
        ),
    )

    xai_service = providers.Singleton(
        LazyClass("core.domain.services.xai_service", "XaiDiagnosticService"),
        inference_engine=inference.inference_engine,
    )

    hierarchical_graph_rag_service = providers.Singleton(
        LazyClass(
            "core.domain.services.hierarchical_graph_rag", "HierarchicalGraphRAGService"
        ),
        neo4j_manager=persistence.graph_persistence_port,
        llm_service=agentic.llm_service,
        partitioner=agentic.community_partitioner,
    )

    complexity_analyser = providers.Singleton(
        LazyClass("core.domain.services.complexity_analyser", "ComplexityAnalyser"),
        prompt_manager=infrastructure.prompt_manager,
        llm_service=agentic.llm_service,
    )

    manga_service = providers.Singleton(
        LazyClass("core.domain.services.manga_service", "MangaService"),
        manga_repository=persistence.manga_repository_adapter,
        suwayomi_adapter=persistence.suwayomi_adapter,
    )

    source_discovery_service = providers.Singleton(
        LazyClass(
            "core.domain.services.source_discovery_service",
            "SourceDiscoveryService",
        ),
        suwayomi_adapter=persistence.suwayomi_adapter,
        manga_repository=persistence.manga_repository_adapter,
    )

    extension_icon_service = providers.Singleton(
        LazyClass(
            "core.domain.services.extension_icon_service",
            "ExtensionIconService",
        ),
        suwayomi_adapter=persistence.suwayomi_adapter,
    )

    extension_catalog_service = providers.Singleton(
        LazyClass(
            "core.domain.services.extension_catalog_service",
            "ExtensionCatalogService",
        ),
        suwayomi_adapter=persistence.suwayomi_adapter,
    )

    source_count_service = providers.Singleton(
        LazyClass(
            "core.domain.services.source_count_service",
            "SourceCountService",
        ),
        suwayomi_adapter=persistence.suwayomi_adapter,
    )

    source_activation_service = providers.Singleton(
        LazyClass(
            "core.domain.services.source_activation_service",
            "SourceActivationService",
        ),
        suwayomi_adapter=persistence.suwayomi_adapter,
        manga_repository=persistence.manga_repository_adapter,
    )

    manga_progress_service = providers.Singleton(
        LazyClass(
            "core.domain.services.manga_progress_service", "MangaProgressService"
        ),
        progress_repository=persistence.manga_progress_repository_adapter,
        suwayomi_adapter=persistence.suwayomi_adapter,
    )

    # Factory (pas Singleton) : ``adapters`` est un Dict résolu à la construction.
    # Un Singleton figerait les adaptateurs à leur première résolution, ce qui
    # rendrait `persistence.anilist_adapter.override(...)` inopérant pour tout
    # appel ultérieur (piège vu en test : le premier accès — même via une vue
    # qui échoue ensuite sur la permission — gèle des adaptateurs réels pour
    # le reste du process). ``repository`` et les adaptateurs restent des
    # Singletons en amont, donc reconstruire ce service à chaque appel est
    # sans coût.
    manga_tracker_service = providers.Factory(
        LazyClass("core.domain.services.manga_tracker_service", "MangaTrackerService"),
        repository=persistence.tracker_repository_adapter,
        adapters=providers.Dict(
            anilist=persistence.anilist_adapter,
            myanimelist=persistence.myanimelist_adapter,
        ),
    )

    # Factory (pas Singleton) : le chantier précédent a montré qu'un Singleton
    # fige ses dépendances à la première résolution, ce qui rend inopérant
    # tout `override()` de test (des tests finissaient par appeler de vraies
    # API externes faute de pouvoir substituer l'adaptateur après coup).
    manga_category_service = providers.Factory(
        LazyClass(
            "core.domain.services.manga_category_service", "MangaCategoryService"
        ),
        repository=persistence.manga_category_repository_adapter,
    )

    voice_ingestion_service = providers.Singleton(
        LazyClass(
            "core.domain.services.voice_ingestion_service", "VoiceIngestionService"
        ),
        voice_profile_repository=persistence.voice_profile_adapter,
    )

    synthetic_validation_service = providers.Singleton(
        LazyClass("core.domain.services.validation_gate", "SyntheticValidationService"),
        inference_engine=inference.inference_engine,
        gold_dataset_port=persistence.gold_dataset_adapter,
        guardrail_service=guardrail_service,
        xai_service=xai_service,
    )
