from dependency_injector import containers, providers
from django.conf import settings

from .lazy import LazyClass


def _lifecycle_class() -> LazyClass:
    """Choisit l'implémentation du cycle de vie Suwayomi.

    Résolu à l'import, depuis `core.config` — la même source que celle que lit
    l'adaptateur GCE, pour qu'il n'y ait pas deux vérités sur le mode actif.
    On rend un `LazyClass` : le module de l'adaptateur n'est importé qu'à la
    première instanciation, donc `googleapiclient` n'est jamais chargé en local.

    Un `providers.Selector` serait le motif « naturel », mais il n'expose ni
    `.reset()` ni la sémantique Singleton dont les tests ont besoin pour
    remplacer proprement l'implémentation.
    """
    from core.config import settings as app_settings

    if getattr(app_settings, "SUWAYOMI_LIFECYCLE", "null") == "gce":
        return LazyClass(
            "adapters.infrastructure.gce_lifecycle_adapter", "GceLifecycleAdapter"
        )
    return LazyClass(
        "adapters.infrastructure.null_lifecycle_adapter", "NullLifecycleAdapter"
    )


class PersistenceContainer(containers.DeclarativeContainer):
    repository = providers.Singleton(
        LazyClass(
            "adapters.persistence.unified_repository_adapter",
            "UnifiedRepositoryAdapter",
        ),
        project_root=settings.PROJECT_ROOT,
    )

    django_repository = providers.Callable(lambda repo: repo.django, repository)

    vector_store = providers.Singleton(
        "adapters.persistence.pg_vector_store_adapter.PgVectorStoreAdapter"
    )

    graph_persistence_port = providers.Singleton(
        LazyClass("adapters.persistence.neo4j_graph_adapter", "Neo4jGraphAdapter")
    )

    semantic_cache_adapter = providers.Singleton(
        LazyClass(
            "adapters.persistence.django_semantic_cache_adapter",
            "DjangoSemanticCacheAdapter",
        )
    )
    feedback_adapter = providers.Singleton(
        LazyClass(
            "adapters.persistence.django_feedback_adapter", "DjangoFeedbackAdapter"
        )
    )
    eval_adapter = providers.Singleton(
        LazyClass("adapters.persistence.django_eval_adapter", "DjangoEvalAdapter")
    )
    gold_dataset_adapter = providers.Singleton(
        LazyClass(
            "adapters.persistence.django_gold_dataset_adapter",
            "DjangoGoldDatasetAdapter",
        )
    )
    colbert_adapter = providers.Singleton(
        LazyClass(
            "adapters.persistence.colbert_adapter", "LateInteractionColBERTAdapter"
        )
    )
    fandom_adapter = providers.Singleton(
        LazyClass("adapters.persistence.fandom_adapter", "FandomAdapter")
    )

    suwayomi_adapter = providers.Singleton(
        LazyClass("adapters.persistence.suwayomi_adapter", "SuwayomiAdapter")
    )

    # Le choix de l'implémentation se fait dans `_lifecycle_class` et nulle part
    # ailleurs : les vues ne connaissent que le port. `null` est le défaut, donc
    # un environnement non configuré se comporte exactement comme avant.
    suwayomi_lifecycle = providers.Singleton(_lifecycle_class())

    anilist_adapter = providers.Singleton(
        LazyClass("adapters.trackers.anilist_adapter", "AniListAdapter")
    )

    myanimelist_adapter = providers.Singleton(
        LazyClass("adapters.trackers.myanimelist_adapter", "MyAnimeListAdapter")
    )

    tracker_repository_adapter = providers.Singleton(
        LazyClass(
            "adapters.persistence.django_tracker_repository_adapter",
            "DjangoTrackerRepositoryAdapter",
        )
    )

    voice_profile_adapter = providers.Singleton(
        LazyClass(
            "adapters.persistence.django_voice_profile_adapter",
            "DjangoVoiceProfileAdapter",
        )
    )

    manga_repository_adapter = providers.Singleton(
        LazyClass(
            "adapters.persistence.django_manga_repository_adapter",
            "DjangoMangaRepositoryAdapter",
        )
    )

    manga_progress_repository_adapter = providers.Singleton(
        LazyClass(
            "adapters.persistence.django_manga_progress_repository_adapter",
            "DjangoMangaProgressRepositoryAdapter",
        )
    )

    manga_category_repository_adapter = providers.Singleton(
        LazyClass(
            "adapters.persistence.django_manga_category_repository_adapter",
            "DjangoMangaCategoryRepositoryAdapter",
        )
    )

    safety_adapter = providers.Singleton(
        LazyClass("adapters.persistence.django_safety_adapter", "DjangoSafetyAdapter")
    )

    session_state_adapter_factory = providers.Factory(
        LazyClass(
            "adapters.persistence.session_state_adapter", "DjangoSessionStateAdapter"
        )
    )

    feature_store_adapter = providers.Singleton(
        LazyClass(
            "adapters.persistence.feature_store_adapter",
            "FeatureStoreAdapter",
        )
    )
