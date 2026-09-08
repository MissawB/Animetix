# -*- coding: utf-8 -*-
"""
Celery Pipeline Tasks for Animetix.
Migrated from Dagster pipelines to achieve a lightweight orchestration engine.
"""

import sys  # noqa: E402
from pathlib import Path  # noqa: E402

from animetix_project.logging_config import get_logger  # noqa: E402

from animetix.tasks_client import enqueue_task  # noqa: E402
from animetix.tasks_registry import register_task  # noqa: E402

logger = get_logger("animetix." + __name__)

# Setup python path to import pipeline modules cleanly
BASE_DIR = Path(__file__).resolve().parent.parent.parent.parent
PIPELINE_DIR = BASE_DIR / "pipeline"

for path in [
    str(PIPELINE_DIR),
    str(PIPELINE_DIR / "mlops"),
    str(PIPELINE_DIR / "anime"),
    str(PIPELINE_DIR / "manga"),
    str(PIPELINE_DIR / "games"),
    str(PIPELINE_DIR / "actors"),
    str(PIPELINE_DIR / "characters"),
]:
    if path not in sys.path:
        sys.path.insert(0, path)


@register_task("run_daily_ingestion_workflow")
def run_daily_ingestion_workflow():
    """
    Orchestration globale de l'ingestion quotidienne de données (3h00).
    """
    logger.info("🚀 Starting Daily Ingestion Workflow...")

    # 1. Characters Ingestion & Vectorization
    try:
        from characters import (
            filter_characters,  # noqa: E402
            ingest_characters,
            refine_characters,
            train_vibe_characters,
            vectorize_characters,
        )

        logger.info("Ingesting raw characters...")
        ingest_characters.run_ingestion()
        logger.info("Refining characters...")
        refine_characters.run_refinement()
        logger.info("Filtering characters...")
        filter_characters.run_filtering()
        logger.info("Training characters vibe model...")
        train_vibe_characters.run_training()
        logger.info("Vectorizing characters...")
        vectorize_characters.run_vectorization()
        logger.info("✅ Characters Ingestion & Vectorization Complete.")
    except Exception as e:
        logger.error(f"❌ Error in Characters Ingestion: {e}", exc_info=True)

    # 2. Actors Ingestion & Mapping
    try:
        from actors import (
            cross_media_mapping,
            filter_actors,  # noqa: E402
            ingest_actors,
            vectorize_actors,
        )

        logger.info("Ingesting raw actors...")
        ingest_actors.run_ingestion()
        logger.info("Filtering actors...")
        filter_actors.run_filtering()
        logger.info("Vectorizing actors...")
        vectorize_actors.run_vectorization()
        logger.info("Mapping actors to characters...")
        cross_media_mapping.run_mapping()
        logger.info("✅ Actors Ingestion & Mapping Complete.")
    except Exception as e:
        logger.error(f"❌ Error in Actors Ingestion: {e}", exc_info=True)

    # 3. Combat Data Ingestion
    try:
        from characters import combat_data, vectorize_combat  # noqa: E402

        logger.info("Ingesting raw combat data...")
        combat_data.run_combat_data_ingestion(limit=20)
        logger.info("Vectorizing combat data...")
        vectorize_combat.run_combat_vectorization()
        logger.info("✅ Combat Ingestion Complete.")
    except Exception as e:
        logger.error(f"❌ Error in Combat Ingestion: {e}", exc_info=True)

    # 4. Games Ingestion
    try:
        from games import filter_games, ingest_games, vectorize_games  # noqa: E402

        logger.info("Ingesting games...")
        ingest_games.run_ingestion()
        logger.info("Filtering games...")
        filter_games.run_filtering()
        logger.info("Vectorizing games...")
        vectorize_games.run_vectorization()
        logger.info("✅ Games Ingestion Complete.")
    except Exception as e:
        logger.error(f"❌ Error in Games Ingestion: {e}", exc_info=True)

    # 5. Anime Ingestion & Reconciliation
    try:
        from anime import (
            fetch_themes,
            filter_anime,  # noqa: E402
            ingest_anime,
            reconcile_drift,
            train_vibe_anime,
            vectorize_anime,
        )

        logger.info("Ingesting anime...")
        ingest_anime.run_ingestion()
        logger.info("Reconciling anime drift...")
        reconcile_drift.run_reconciliation()
        logger.info("Filtering anime...")
        filter_anime.run_filtering()
        logger.info("Fetching anime themes...")
        fetch_themes.run_fetching(limit=100)
        logger.info("Training anime vibe model...")
        train_vibe_anime.run_training()
        logger.info("Vectorizing anime...")
        vectorize_anime.run_vectorization()
        logger.info("✅ Anime Ingestion Complete.")
    except Exception as e:
        logger.error(f"❌ Error in Anime Ingestion: {e}", exc_info=True)

    # 6. Manga Ingestion
    try:
        from manga import (
            fetch_covers,
            filter_manga,  # noqa: E402
            ingest_manga,
            train_vibe_manga,
            vectorize_manga,
        )

        logger.info("Ingesting manga...")
        ingest_manga.run_ingestion()
        logger.info("Filtering manga...")
        filter_manga.run_filtering()
        logger.info("Fetching manga covers...")
        fetch_covers.run_fetching(limit=100)
        logger.info("Training manga vibe model...")
        train_vibe_manga.run_training()
        logger.info("Vectorizing manga...")
        vectorize_manga.run_vectorization()
        logger.info("✅ Manga Ingestion Complete.")
    except Exception as e:
        logger.error(f"❌ Error in Manga Ingestion: {e}", exc_info=True)

    # 7. Enrichment Scrapers
    try:
        import advanced_scrapers  # noqa: E402
        import enrich_db_scraper  # noqa: E402
        import expert_scrapers  # noqa: E402
        import specialized_scrapers  # noqa: E402

        logger.info("Running general semantic enrichment...")
        enrich_db_scraper.run_enrichment(limit=10)
        logger.info("Running specialized scrapers (Casting VO/VF)...")
        specialized_scrapers.run_tripartite_enrichment(limit=5)
        logger.info("Running advanced scrapers (Arcs, fillers, IGDB)...")
        advanced_scrapers.run_tripartite_enrichment(limit=5)
        logger.info("Running expert scrapers (Streaming, pilgrimage)...")
        expert_scrapers.run_tripartite_enrichment(limit=5)
        logger.info("✅ Enrichment Scrapers Complete.")
    except Exception as e:
        logger.error(f"❌ Error in Enrichment Scrapers: {e}", exc_info=True)

    # 8. (RETIRÉE le 2026-09-08) La synchronisation du graphe Neo4j vivait ici,
    # en DERNIÈRE position — et n'a donc jamais été atteinte : ce workflow
    # n'a jamais dépassé le raffinement des personnages avant son délai d'une
    # heure. C'est l'une des trois raisons pour lesquelles le graphe est resté
    # vide depuis toujours (les deux autres : un chemin faux d'un niveau, et un
    # catalogue absent qui rendait 0 en silence — corrigées dans
    # `pipeline/neo4j_sync.py`).
    #
    # Elle vit désormais dans sa propre commande, exécutable seule :
    #     python manage.py sync_graph
    # qui refuse de rendre la main en succès sur une base injoignable ou sur
    # zéro nœud écrit. Ne PAS la remettre ici : ce job est de surcroît en pause
    # depuis le 2026-09-07 pour son coût GPU.

    logger.info("🎉 Daily Ingestion Workflow Finished.")
    return "SUCCESS"


@register_task("run_daily_maintenance_workflow")
def run_daily_maintenance_workflow():
    """
    Orchestration globale de la maintenance MLOps quotidienne (5h00).
    """
    logger.info("🚀 Starting Daily Maintenance & MLOps Workflow...")

    # 0. Lore World Map (graph communities). EN PREMIER, délibérément : c'est
    # la seule étape de ce workflow dont un utilisateur voit le produit, et un
    # `try/except` ne protège pas d'un SIGKILL. Mesuré le 2026-08-11 : le job
    # se faisait tuer par l'OOM killer (signal 9, conteneur de 4 Gio) avant
    # d'arriver ici, et sur 30 jours de logs ni "Generating the Lore World
    # Map" ni "Daily Maintenance Workflow Finished" n'apparaissaient une seule
    # fois — la carte servie par /graph/map/ n'était donc jamais régénérée.
    # Le partitionnement enchaîne un appel LLM par communauté et ne peut pas
    # tenir dans une requête HTTP : l'endpoint ne fait que lire ce cache.
    try:
        from django.core.management import call_command  # noqa: E402

        logger.info("Generating the Lore World Map...")
        call_command("generate_world_map")
    except Exception as e:
        logger.error(f"❌ Error in World Map generation: {e}", exc_info=True)

    # 1. Graph Healer Agent
    try:
        from mlops import graph_healer  # noqa: E402

        logger.info("Running self-healing graph healer...")
        graph_healer.run_graph_healer()
    except Exception as e:
        logger.error(f"❌ Error in Graph Healer: {e}", exc_info=True)

    # 2. Continuous Pre-training (CPT)
    try:
        from mlops import continuous_pretraining  # noqa: E402

        logger.info("Running continuous pre-training...")
        continuous_pretraining.run_cpt()
    except Exception as e:
        logger.error(f"❌ Error in Continuous Pretraining: {e}", exc_info=True)

    # 3. Fine-tuning Instruction Dataset generation
    #
    # `train_expert_model.run_expert_training()` a été RETIRÉ d'ici le
    # 2026-09-08, et ce n'était pas un réglage à ajuster. Il charge un 7B
    # (`unsloth/DeepSeek-R1-Distill-Qwen-7B`) pour un QLoRA avec `SFTTrainer`,
    # `peft` et bf16/fp16, dans un conteneur **2 vCPU / 4 Gio sans GPU** : il ne
    # peut structurellement pas aboutir.
    #
    # Ce qu'il coûtait, mesuré sur les logs de la nuit du 8 septembre : la carte
    # du monde était bien produite (étape 0, 03:06), puis
    # `Container terminated on signal 9` dans `datasets` `.map()`. **Un SIGKILL
    # n'est pas rattrapé par le `try/except` qui enveloppe chaque étape**, donc
    # les étapes 4 à 7 ne tournaient jamais — l'ordre est la seule protection,
    # et il ne protégeait que ce qui passait avant.
    #
    # La génération du dataset reste : elle est bon marché et son produit sert
    # au réentraînement, le jour où un GPU sera disponible (cf. TODO, item
    # « Fine-tune otaku »).
    try:
        from mlops import finetuning_dataset  # noqa: E402

        logger.info("Generating fine-tuning instruction dataset...")
        finetuning_dataset.run_generate_instruction_dataset()
    except Exception as e:
        logger.error(f"❌ Error in fine-tuning dataset generation: {e}", exc_info=True)

    # 4. Latent Space Visualisation
    try:
        from mlops import latent_space_viz  # noqa: E402

        logger.info("Running latent space visualization sync...")
        latent_space_viz.run_visualization()
    except Exception as e:
        logger.error(f"❌ Error in Latent Space Viz: {e}", exc_info=True)

    # 5. Evaluation metrics (RAGAS / custom judge)
    #
    # L'étape « Speculative Draft Distillation » qui occupait ce numéro
    # importait `mlops.distillation`, absent du dépôt : elle ne pouvait que
    # lever ImportError et journaliser une traceback, chaque nuit. Idem pour
    # `legacy_retrieval_metrics()`, dont tout le corps dépendait de
    # `pipeline.mlops.evaluation_metrics_evaluator`, absent lui aussi. Les deux
    # sont supprimées (constat du 2026-08-11) ; un garde interdit leur retour,
    # cf. tests/pipeline_logic/test_pipeline_module_references_exist.py.
    try:
        from mlops import evaluation_metrics  # noqa: E402

        logger.info("Running RAGAS and custom judge performance comparison...")
        evaluation_metrics.ragas_performance_comparison()
    except Exception as e:
        logger.error(f"❌ Error in Evaluation Metrics: {e}", exc_info=True)

    # 7. Regression Benchmark
    try:
        from evaluation import regression_benchmark  # noqa: E402

        logger.info("Running AI regression benchmarks...")
        regression_benchmark.run_regression_test()
    except Exception as e:
        logger.error(f"❌ Error in Regression Benchmark: {e}", exc_info=True)

    # (la carte du monde est générée en étape 0, voir en tête de la fonction)

    logger.info("🎉 Daily Maintenance Workflow Finished.")
    return "SUCCESS"


@register_task("run_hourly_monitoring_workflow")
def run_hourly_monitoring_workflow():
    """
    Monitoring de santé et détection de dérive (Toutes les heures).
    """
    logger.info("🚀 Starting Hourly Monitoring Workflow...")

    # 0. Global Alert & Health Check
    try:
        from django.contrib.auth import get_user_model  # noqa: E402

        from animetix.containers import get_container  # noqa: E402

        container = get_container()
        alert_service = container.core.alert_service()

        # On récupère le premier administrateur pour envoyer les alertes
        User = get_user_model()
        admin = User.objects.filter(is_superuser=True).first()
        if admin:
            logger.info(f"Running global health check for admin {admin.username}...")
            alert_service.check_and_alert(admin_user_id=admin.id)
        else:
            logger.warning("No superuser found to receive alerts.")
    except Exception as e:
        logger.error(f"❌ Error in Global Alert Check: {e}", exc_info=True)

    # 1. Monitor Inference Health
    try:
        from mlops import rlhf_pipeline  # noqa: E402

        logger.info("Monitoring inference API health...")
        rlhf_pipeline.monitor_inference_health()
    except Exception as e:
        logger.error(f"❌ Error in Monitor Inference Health: {e}", exc_info=True)

    # 2. Knowledge Drift Check
    try:
        from evaluation import drift_detection  # noqa: E402

        logger.info("Checking knowledge drift...")
        drift_detection.run_drift_detection()
    except Exception as e:
        logger.error(f"❌ Error in Drift Detection: {e}", exc_info=True)

    # 3. AI Regression Test
    try:
        from evaluation import regression_benchmark  # noqa: E402

        logger.info("Running AI regression test...")
        regression_benchmark.run_regression_test()
    except Exception as e:
        logger.error(f"❌ Error in Regression Benchmark: {e}", exc_info=True)

    logger.info("🎉 Hourly Monitoring Workflow Finished.")
    return "SUCCESS"


@register_task("check_gold_dataset_sensor_task")
def check_gold_dataset_sensor_task():
    """
    Sensor périodique qui vérifie s'il y a 100+ nouvelles entrées GoldDataset validées.
    Enregistre l'état en cache pour éviter les doublons.
    """
    logger.info("🔍 Running Gold Dataset Sensor...")
    from django.core.cache import cache  # noqa: E402

    from animetix.models import GoldDatasetEntry  # noqa: E402

    validated_count = GoldDatasetEntry.objects.filter(is_validated=True).count()
    last_count = cache.get("auto_lora_last_count", 0)

    if validated_count >= last_count + 100:
        logger.info(
            f"🚀 LoRA Trigger condition met: {validated_count} validated, last count was {last_count}."
        )
        cache.set("auto_lora_last_count", validated_count)

        # Déclenche l'entraînement
        try:
            enqueue_task("run_star_training_cycle_task")
            logger.info("✅ LoRA training task queued via Cloud Tasks.")
        except Exception as e:
            logger.error(f"❌ Error triggering training from sensor: {e}")
        return "TRIGGERED"

    logger.info(
        f"ℹ️ Gold Dataset Sensor finished. Count={validated_count}, Last={last_count}. Threshold (100) not met."
    )
    return "NO_TRIGGER"


@register_task("check_dpo_feedback_sensor_task")
def check_dpo_feedback_sensor_task():
    """
    Sensor périodique qui vérifie s'il y a 100+ nouvelles entrées DPO.
    Enregistre l'état en cache pour éviter les doublons.
    """
    logger.info("🔍 Running DPO Feedback Sensor...")
    from django.core.cache import cache  # noqa: E402

    from animetix.models import AIFeedback  # noqa: E402

    try:
        total_feedbacks = AIFeedback.objects.count()
    except Exception:
        total_feedbacks = 0

    last_count = cache.get("auto_dpo_last_count", 0)

    if total_feedbacks >= last_count + 100:
        logger.info(
            f"🚀 DPO Trigger condition met: {total_feedbacks} feedbacks, last count was {last_count}."
        )
        cache.set("auto_dpo_last_count", total_feedbacks)

        # Déclenche l'entraînement
        try:
            from pipeline.mlops.trl_ops import (  # noqa: E402
                trigger_lora_training,
                trl_ready_dataset,
            )

            dataset_path = trl_ready_dataset(config=None)
            trigger_lora_training(dataset_path=dataset_path)
            logger.info("✅ DPO training triggered successfully.")
        except Exception as e:
            logger.error(f"❌ Error triggering DPO training from sensor: {e}")
        return "TRIGGERED"

    logger.info(
        f"ℹ️ DPO Feedback Sensor finished. Count={total_feedbacks}, Last={last_count}. Threshold (100) not met."
    )
    return "NO_TRIGGER"
