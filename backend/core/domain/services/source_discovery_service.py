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

# Huit requêtes de front, sans noyer un Suwayomi qui tourne sur une machine à
# 2 vCPU. Le budget n'est PAS d'une requête par source : une source qui répond
# sans correspondance exacte est réinterrogée avec les titres alternatifs (voir
# `_search`), donc ~25 sources coûtent jusqu'à ~100 recherches à 1-3 s, soit
# ~40 s dans le pire cas et ~10 s quand le titre principal suffit.
_MAX_WORKERS = 8

# Une source française indexe « L'Attaque des Titans » là où le catalogue
# porte « Shingeki no Kyojin » : le titre principal ne rend alors rien, et un
# titre alternatif sert de requête de repli. Sans plafond, une fiche à vingt
# titres alternatifs multiplierait par vingt le coût d'une découverte, sur une
# machine qui se réveille pour l'occasion.
_MAX_FALLBACK_QUERIES = 3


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
        extension_pkg: Optional[str] = None,
    ) -> Dict[str, List[Dict[str, Any]]]:
        # Déplier une extension ne sonde QUE ses déclinaisons de langue. C'est
        # ce qui évite les 61 recherches MangaDex à la découverte initiale : on
        # ne paie les langues que des extensions réellement ouvertes.
        if extension_pkg:
            sources = [s for s in sources if s.get("pkg") == extension_pkg]

        if len(sources) > max_sources:
            raise TooManySourcesError(
                f"{len(sources)} sources demandées, plafond {max_sources}"
            )

        manga = self.manga_repository.get_manga(manga_id)
        if manga is None:
            logger.info("découverte demandée pour une fiche inconnue: %s", manga_id)
            return {"bindings": [], "suggestions": [], "unreachable": []}

        known_titles = self._known_titles(manga)
        queries = self._queries(manga)
        bindings: List[Dict[str, Any]] = []
        suggestions: List[Dict[str, Any]] = []
        unreachable: List[Dict[str, Any]] = []

        with ThreadPoolExecutor(max_workers=_MAX_WORKERS) as pool:
            futures = {
                pool.submit(self._search, source, queries, known_titles): source
                for source in sources
            }
            for future in as_completed(futures):
                source = futures[future]
                try:
                    candidates = future.result()
                except Exception as exc:  # noqa: BLE001
                    # Une source en panne n'emporte pas les autres : une
                    # découverte partielle est un résultat, pas un échec.
                    # `warning` + traceback et non `info` : sans la pile, un
                    # bug de programmation (AttributeError, TypeError) est
                    # indiscernable d'une panne réseau, à un niveau que
                    # personne ne lit.
                    logger.warning(
                        "source %s muette: %s", source.get("id"), exc, exc_info=True
                    )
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

    @staticmethod
    def _queries(manga: Any) -> List[str]:
        """Le titre principal, puis jusqu'à trois titres alternatifs en repli.

        Repris dans l'ordre où ils sont posés sur la fiche : la première
        requête qui donne une CORRESPONDANCE EXACTE arrête la recherche (voir
        `_search`).
        """
        queries: List[str] = []
        primary = getattr(manga, "title", None)
        if primary:
            queries.append(primary)

        fallback_count = 0
        for alt in getattr(manga, "alternative_titles", None) or []:
            if fallback_count >= _MAX_FALLBACK_QUERIES:
                break
            if not alt:
                continue
            queries.append(alt)
            fallback_count += 1

        return queries

    def _search(
        self,
        source: Dict[str, Any],
        queries: List[str],
        known_titles: List[Optional[str]],
    ) -> List[Dict[str, Any]]:
        """Essaie chaque requête dans l'ordre, s'arrête à la première EXACTE.

        S'arrêter à la première réponse non vide annulait le repli en pratique :
        les moteurs des sources rendent rarement zéro résultat, chercher
        « Shingeki no Kyojin » sur une source française rend du bruit — donc
        non vide, donc « L'Attaque des Titans » n'était jamais essayé. Le cas
        d'usage qui justifie le repli était exactement celui qui échouait.

        Faute d'exact, on rend les candidats de la PREMIÈRE réponse non vide :
        `_classify` en tire une suggestion plutôt que rien.
        """
        first_non_empty: List[Dict[str, Any]] = []
        for query in queries:
            response = self.suwayomi_adapter.search_manga(
                source_id=str(source.get("id")), query=query, page=1
            )
            candidates = (response or {}).get("mangas") or []
            if not candidates:
                continue
            if any(titles_match(c.get("title"), known_titles) for c in candidates):
                return candidates
            if not first_non_empty:
                first_non_empty = candidates
        return first_non_empty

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
