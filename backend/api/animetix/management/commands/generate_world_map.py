"""Pre-computes the Lore World Map and stores it in the cache.

The partitioning chains one LLM call per community, which is far too slow to run
inside an HTTP request (prod served a 503 after 43s, so the cache never filled
and the endpoint answered "generating" forever). Generation therefore lives here,
run by ``sync_graph`` once the graph changed; ``GraphWorldMapView`` only ever reads
the cache.
"""

import logging

from django.core.cache import cache
from django.core.management.base import BaseCommand

from animetix.api.graph import WORLD_MAP_CACHE_KEY

logger = logging.getLogger("animetix.graph.world_map")

# La carte ne se régénère qu'après un `sync_graph` (manuel, rare) depuis le
# 2026-09-12 : plus aucune régénération planifiée. Un TTL — c'était 7 jours,
# calé sur un rafraîchissement quotidien — la ferait expirer entre deux
# synchros et `/graph/map/` rendrait 202 « generating » pour toujours. Elle ne
# périme donc pas ; seule une nouvelle génération la remplace.
CACHE_TTL_SECONDS = None


class Command(BaseCommand):
    help = "Generates the Lore World Map (graph communities) and caches it."

    def handle(self, *args, **options):
        from animetix.containers import get_container

        container = get_container()
        partitioner = container.agentic.community_partitioner()

        # Réveiller le brain AVANT de router les résumés. Hors hôte la chaîne
        # est [brain, gemini] et la sonde de routage abandonne à 5 s ; un L4
        # endormi met ~3 min à répondre (192 s mesurés le 2026-09-12), donc
        # sans cette attente chaque résumé partait vers Gemini. Un brain qui
        # reste endormi n'arrête pas le job : les résumés prennent leur forme
        # déterministe.
        self.stdout.write("Waking the brain (cold start can take minutes)...")
        if container.inference.brain_api_adapter().wake_up(max_wait_s=600):
            self.stdout.write("Brain online: summaries will use it.")
        else:
            self.stdout.write(
                self.style.WARNING(
                    "Brain asleep or degraded: summaries fall back to their "
                    "deterministic form."
                )
            )

        self.stdout.write("Partitioning the knowledge graph...")
        communities = partitioner.run_partitioning()

        # The endpoint's contract with the frontend is a JSON array. Caching
        # anything else is what surfaced as "e?.map is not a function".
        if not isinstance(communities, list):
            raise ValueError(
                f"run_partitioning() must return a list, got {type(communities).__name__}"
            )

        cache.set(WORLD_MAP_CACHE_KEY, communities, timeout=CACHE_TTL_SECONDS)
        logger.info("World map cached: %d communities", len(communities))
        self.stdout.write(
            self.style.SUCCESS(f"World map cached: {len(communities)} communities.")
        )
