"""Trouve sur quelles sources Suwayomi une fiche existe.

L'éventail vit ici et non côté client — contrairement à `useGlobalSearch`, qui
sert l'explorateur. La différence est le livrable : là-bas un affichage vivant,
ici une liaison DURABLE partagée par tous les visiteurs, qui doit survivre à une
navigation et n'être faite qu'une fois.
"""

import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any, Dict, List, Optional

from core.domain.title_matching import titles_match

logger = logging.getLogger("animetix.manga.discovery")

# Huit requêtes de front : ~25 recherches à 1-3 s tiennent alors en ~10 s, sans
# noyer un Suwayomi qui tourne sur une machine à 2 vCPU.
_MAX_WORKERS = 8


class TooManySourcesError(ValueError):
    """Le client a demandé plus de sources que le plafond."""


class SourceDiscoveryService:
    def __init__(self, suwayomi_adapter: Any, manga_repository: Any) -> None:
        self.suwayomi_adapter = suwayomi_adapter
        self.manga_repository = manga_repository

    def discover(
        self,
        manga_id: str,
        sources: List[Dict[str, Any]],
        max_sources: int = 40,
    ) -> Dict[str, List[Dict[str, Any]]]:
        if len(sources) > max_sources:
            raise TooManySourcesError(
                f"{len(sources)} sources demandées, plafond {max_sources}"
            )

        manga = self.manga_repository.get_manga(manga_id)
        if manga is None:
            logger.info("découverte demandée pour une fiche inconnue: %s", manga_id)
            return {"bindings": [], "suggestions": [], "unreachable": []}

        known_titles = self._known_titles(manga)
        bindings: List[Dict[str, Any]] = []
        suggestions: List[Dict[str, Any]] = []
        unreachable: List[Dict[str, Any]] = []

        with ThreadPoolExecutor(max_workers=_MAX_WORKERS) as pool:
            futures = {
                pool.submit(self._search, source, manga.title): source
                for source in sources
            }
            for future in as_completed(futures):
                source = futures[future]
                try:
                    candidates = future.result()
                except Exception as exc:  # noqa: BLE001
                    # Une source en panne n'emporte pas les autres : une
                    # découverte partielle est un résultat, pas un échec.
                    logger.info("source %s muette: %s", source.get("id"), exc)
                    unreachable.append(
                        {"source_id": source.get("id"), "name": source.get("name")}
                    )
                    continue
                self._classify(
                    manga, source, candidates, known_titles, bindings, suggestions
                )

        return {
            "bindings": bindings,
            "suggestions": suggestions,
            "unreachable": unreachable,
        }

    def _search(self, source: Dict[str, Any], query: str) -> List[Dict[str, Any]]:
        response = self.suwayomi_adapter.search_manga(
            source_id=str(source.get("id")), query=query, page=1
        )
        return (response or {}).get("mangas") or []

    @staticmethod
    def _known_titles(manga: Any) -> List[Optional[str]]:
        titles = [
            getattr(manga, "title", None),
            getattr(manga, "title_english", None),
            getattr(manga, "title_native", None),
        ]
        titles.extend(getattr(manga, "alternative_titles", None) or [])
        return titles

    def _classify(
        self,
        manga: Any,
        source: Dict[str, Any],
        candidates: List[Dict[str, Any]],
        known_titles: List[Optional[str]],
        bindings: List[Dict[str, Any]],
        suggestions: List[Dict[str, Any]],
    ) -> None:
        from animetix.models import MangaSourceBinding

        exact = next(
            (c for c in candidates if titles_match(c.get("title"), known_titles)), None
        )
        if exact is None:
            # On rend le MEILLEUR candidat comme suggestion, sans le persister :
            # confirmer est un geste de l'utilisateur, pas une supposition.
            if candidates:
                suggestions.append(self._payload(source, candidates[0]))
            return

        binding, _created = MangaSourceBinding.objects.update_or_create(
            manga=manga,
            source_id=str(source.get("id")),
            defaults={
                "suwayomi_manga_id": str(exact.get("id")),
                "source_name": source.get("name") or "",
                "extension_pkg": source.get("pkg") or "",
                "lang": source.get("lang") or "",
                "matched_title": exact.get("title") or "",
            },
        )
        bindings.append(self._payload(source, exact, binding_id=binding.id))

    @staticmethod
    def _payload(
        source: Dict[str, Any],
        candidate: Dict[str, Any],
        binding_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        return {
            "id": binding_id,
            "source_id": str(source.get("id")),
            "source_name": source.get("name") or "",
            "extension_pkg": source.get("pkg") or "",
            "lang": source.get("lang") or "",
            "suwayomi_manga_id": str(candidate.get("id")),
            "matched_title": candidate.get("title") or "",
        }
