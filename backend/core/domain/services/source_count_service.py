"""Compte les chapitres de sources déjà liées, sans rien basculer.

Sans ce service, `chapter_count` n'est écrit qu'à l'activation : toute source
non activée affiche « — ch », et la barre de couverture ne compare rien. Choisir
la source la plus complète demandait alors de les activer une par une.

On paie au moment où l'on regarde — à l'ouverture de la fenêtre des autres
sources, et pour la seule langue affichée.
"""

import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any, Dict, List

logger = logging.getLogger("animetix.manga.counts")

# Même budget que la découverte : huit requêtes de front sans noyer un Suwayomi
# à 2 vCPU. Ici chaque source coûte UN `get_chapters`, pas une cascade de
# recherches — le pire cas est donc bien plus court qu'une découverte.
_MAX_WORKERS = 8

# Une langue de la fenêtre, pas le catalogue entier. MangaDex seul a 61
# déclinaisons : compter « toutes les sources » rendrait ce geste aussi cher
# qu'une découverte, alors qu'il sert justement à l'éviter.
_MAX_COUNTED = 20


class TooManyBindingsError(ValueError):
    """Le client a demandé plus de liaisons que le plafond."""


class SourceCountService:
    def __init__(self, suwayomi_adapter: Any) -> None:
        self.suwayomi_adapter = suwayomi_adapter

    def count(
        self,
        media_id: str,
        binding_ids: List[int],
        max_bindings: int = _MAX_COUNTED,
    ) -> Dict[str, Any]:
        """Écrit `chapter_count` pour les liaisons demandées.

        Ne touche NI `is_active` NI les chapitres : compter n'est pas basculer.
        Rend `{counts: {id: n}, unreachable: [id]}`.
        """
        from animetix.models import MangaSourceBinding

        if len(binding_ids) > max_bindings:
            raise TooManyBindingsError(
                f"{len(binding_ids)} sources demandées, plafond {max_bindings}"
            )

        bindings = list(
            MangaSourceBinding.objects.filter(
                pk__in=binding_ids,
                manga__external_id=media_id,
                manga__media_type="Manga",
            )
        )

        counts: Dict[int, int] = {}
        unreachable: List[int] = []

        if not bindings:
            return {"counts": counts, "unreachable": unreachable}

        with ThreadPoolExecutor(max_workers=_MAX_WORKERS) as pool:
            futures = {
                pool.submit(self._count_one, binding): binding for binding in bindings
            }
            for future in as_completed(futures):
                binding = futures[future]
                try:
                    nombre = future.result()
                except Exception:  # noqa: BLE001 - une source morte n'en tue pas 19
                    logger.warning(
                        "Comptage impossible pour %s",
                        binding.source_name,
                        exc_info=True,
                    )
                    nombre = None

                if nombre is None:
                    unreachable.append(binding.pk)
                else:
                    counts[binding.pk] = nombre

        if counts:
            for binding in bindings:
                if binding.pk in counts:
                    binding.chapter_count = counts[binding.pk]
            MangaSourceBinding.objects.bulk_update(
                [b for b in bindings if b.pk in counts], ["chapter_count"]
            )

        return {"counts": counts, "unreachable": sorted(unreachable)}

    def _count_one(self, binding: Any) -> Any:
        """Le nombre de chapitres d'une source, ou `None` si on n'en sait rien.

        Une liste vide ne vaut PAS zéro : `get_chapters` passe par `_query`, qui
        avale les erreurs GraphQL et de scraping pour rendre `{}`. Écrire 0
        graverait « cette source n'a rien » sur une panne passagère, et la
        ferait passer pour la moins fournie de la fiche — le même piège que
        `EmptySourceError` évite du côté de l'activation.
        """
        chapters = self.suwayomi_adapter.get_chapters(binding.suwayomi_manga_id) or []
        return len(chapters) or None
