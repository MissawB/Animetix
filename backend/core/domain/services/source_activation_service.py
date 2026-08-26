"""Bascule une fiche manga d'une source Suwayomi à une autre.

Principe : on garde ce qui reste vrai d'une source à l'autre, on jette ce qui
devient un mensonge.
"""

import logging
from typing import Any, Dict, List

from django.db import transaction
from django.utils import timezone

logger = logging.getLogger("animetix.manga.activation")


class EmptySourceError(RuntimeError):
    """La source visée n'a rendu aucun chapitre.

    On refuse la bascule plutôt que de marquer toute la fiche indisponible.
    `get_chapters` passe par `_query`, qui AVALE les erreurs GraphQL et de
    scraping pour rendre `{}` : une liste vide ne distingue donc pas « cette
    œuvre n'a plus de chapitres » d'« la requête a échoué ». Traiter les deux
    pareil viderait une bibliothèque entière sur une panne passagère, en
    rendant un résultat d'apparence légitime.
    """


class SourceActivationService:
    def __init__(self, suwayomi_adapter: Any, manga_repository: Any) -> None:
        self.suwayomi_adapter = suwayomi_adapter
        self.manga_repository = manga_repository

    @transaction.atomic
    def activate(self, binding_id: int) -> Dict[str, int]:
        from animetix.models import MangaPage, MangaReadingProgress, MangaSourceBinding

        binding = MangaSourceBinding.objects.select_related("manga").get(pk=binding_id)
        manga = binding.manga

        # Désactiver AVANT d'activer : la contrainte partielle
        # `one_active_binding_per_manga` refuserait deux actives simultanées.
        MangaSourceBinding.objects.filter(manga=manga, is_active=True).exclude(
            pk=binding.pk
        ).update(is_active=False)
        binding.is_active = True
        binding.last_synced_at = timezone.now()
        binding.save(update_fields=["is_active", "last_synced_at"])

        chapters: List[Dict[str, Any]] = (
            self.suwayomi_adapter.get_chapters(binding.suwayomi_manga_id) or []
        )

        if not chapters:
            raise EmptySourceError(
                f"{binding.source_name} ({binding.lang}) n'a rendu aucun chapitre : "
                "bascule refusée."
            )

        seen_numbers = []
        changed_chapter_ids = []
        for raw in chapters:
            number = float(raw.get("chapterNumber", 0.0) or 0.0)
            external_id = str(raw.get("id"))
            previous = self._existing_external_id(manga, number)
            chapter, _created = self.manga_repository.upsert_chapter(
                manga,
                number,
                raw.get("name", f"Chapitre {number}"),
                external_id=external_id,
            )
            seen_numbers.append(number)
            if not chapter.is_available:
                chapter.is_available = True
                chapter.save(update_fields=["is_available"])
            if previous is not None and previous != external_id:
                changed_chapter_ids.append(chapter.id)

        # Les chapitres dont la source a changé : leurs pages en cache
        # appartiennent à l'ancienne source, et `last_page_read` n'y a plus de
        # sens — la page 14 d'une source n'est pas la page 14 d'une autre.
        # `is_read` et `is_bookmarked` restent vrais et ne sont pas touchés.
        if changed_chapter_ids:
            MangaPage.objects.filter(chapter_id__in=changed_chapter_ids).delete()
            MangaReadingProgress.objects.filter(
                chapter_id__in=changed_chapter_ids
            ).update(last_page_read=0)

        # Absents de la nouvelle source : marqués, JAMAIS supprimés — la
        # progression est en CASCADE sur le chapitre.
        unavailable = self._mark_unavailable(manga, seen_numbers)

        # Seul chemin de production qui CONNAÎT ce décompte : la découverte ne
        # l'a pas sans un appel supplémentaire, et le deviner rendrait un
        # « 308 chapitres » que rien n'a compté. Sans cette écriture la fiche
        # affiche « — ch » à vie.
        binding.chapter_count = len(seen_numbers)
        binding.save(update_fields=["chapter_count"])

        logger.info(
            "bascule de %s vers %s: %d chapitres, %d indisponibles",
            manga.title,
            binding.source_name,
            len(seen_numbers),
            unavailable,
        )
        return {
            "binding_id": binding.id,
            "synced": len(seen_numbers),
            "unavailable": unavailable,
        }

    @staticmethod
    def _existing_external_id(manga: Any, number: float):
        from animetix.models import MangaChapter

        return (
            MangaChapter.objects.filter(manga=manga, number=number)
            .values_list("external_id", flat=True)
            .first()
        )

    @staticmethod
    def _mark_unavailable(manga: Any, seen_numbers: List[float]) -> int:
        from animetix.models import MangaChapter

        return (
            MangaChapter.objects.filter(manga=manga)
            .exclude(number__in=seen_numbers)
            .update(is_available=False)
        )
