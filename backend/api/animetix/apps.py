from django.apps import AppConfig


class AnimetixConfig(AppConfig):
    name = "animetix"
    label = "animetix"

    def ready(self):
        # Injecte l'accès aux settings Django dans le core via ConfigPort,
        # afin que les utilitaires du domaine ne dépendent pas du framework.
        from adapters.infrastructure.django_config_adapter import (  # noqa: E402
            DjangoConfigAdapter,
        )
        from core.config import configure as configure_core  # noqa: E402

        configure_core(DjangoConfigAdapter())

        from .containers import get_container  # noqa: E402

        container = get_container()
        container.wire(
            modules=[
                "animetix.api.games.classic",
                "animetix.api.games.akinetix",
                "animetix.api.games.animinator",
                "animetix.api.games.quiz_who",
                "animetix.api.games.emoji",
                "animetix.api.games.paradox",
                "animetix.api.games.vision",
                "animetix.api.games.sketchix",
                "animetix.api.games.blindtest",
                "animetix.api.games.covertest",
                "animetix.api.games.akinetix_rl",
                "animetix.api.games.archetypist",
                "animetix.api.games.duel",
                "animetix.api.games.world_boss",
                "animetix.api.games.vs_battle",
                "animetix.api.explore",
                "animetix.api.core.accounts",
                "animetix.api.core.config",
                "animetix.api.core.manga",
                "animetix.api.core.media",
                "animetix.api.core.suwayomi",
                "animetix.api.social",
                "animetix.api.social.profile_usage",
                "animetix.api.labs.admin_tools",
                "animetix.api.labs.audio",
                "animetix.api.labs.availability",
                "animetix.api.labs.dashboards",
                "animetix.api.labs.manga",
                "animetix.api.labs.singularity",
                "animetix.api.labs.spatial",
                "animetix.api.labs.video",
                "animetix.api.mlops",
                "animetix.api.graph",
                "animetix.api.cognition",
                "animetix.api.companion",
                "animetix.api.dependencies",
                "animetix.api.developer",
                "animetix.api.monitoring",
                "animetix.api.multiverse",
                "animetix.api.observability",
                "animetix.api.forge_vn",
                "animetix.api.streams",
                "animetix.middleware",
                "animetix.views.common",
            ]
        )
        from animetix.telemetry import init_telemetry  # noqa: E402

        init_telemetry("animetix-web")
        import animetix.signals  # noqa  # noqa: E402
