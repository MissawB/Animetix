"""Export et import de la bibliothèque manga d'un utilisateur.

À ne pas confondre avec `createBackup` de Suwayomi, que le TODO nommait : la
bibliothèque de Suwayomi est VIDE ici et le restera, cette application ne
l'alimente jamais — elle s'en sert comme proxy de sources. Ce qu'on sauvegarde,
c'est la bibliothèque de l'utilisateur dans la base de l'application.
"""

from adapters.persistence.suwayomi_adapter import SuwayomiUnavailableError
from django.utils import timezone
from rest_framework import permissions
from rest_framework.response import Response
from rest_framework.views import APIView

from ...containers import Container

FORMAT = "animetix-manga-library"
VERSION = 1


def _suwayomi_identities(suwayomi_ids):
    """Indirection volontaire : les tests la remplacent sans toucher au
    conteneur d'injection, qui est global au processus."""
    return Container.persistence.suwayomi_adapter().get_manga_identities(suwayomi_ids)


def _split_external_id(external_id):
    """`suwayomi:<sourceId>:<mangaId>` -> `(sourceId, mangaId)`, sinon
    `(None, None)`. Une œuvre venue d'ailleurs n'a pas d'identité portable ;
    elle reste exportable, mais ne se restaurera que sur cette instance."""
    parts = (external_id or "").split(":")
    if len(parts) != 3 or parts[0] != "suwayomi":
        return None, None
    try:
        return parts[1], int(parts[2])
    except (TypeError, ValueError):
        return None, None


class LibraryExportView(APIView):
    """Rend la bibliothèque de l'utilisateur sous forme de fichier."""

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        from animetix.models import FavoriteManga, MangaCategory, MangaReadingProgress

        user = request.user

        favorites = {
            f.manga_id: f
            for f in FavoriteManga.objects.filter(
                user=user, manga__media_type="Manga"
            ).select_related("manga")
        }
        # Les catégories pointent vers le FAVORI, pas vers l'œuvre : une œuvre
        # n'est catégorisable que si elle est favorite.
        # `prefetch_related` : sans lui, `category.favorites` refait une requête
        # SQL PAR catégorie (N+1) — une seule requête suffit, groupée par la
        # relation M2M.
        categories = list(
            MangaCategory.objects.filter(user=user)
            .prefetch_related("favorites")
            .order_by("position", "name")
        )
        names_by_favorite = {}
        for category in categories:
            for favorite in category.favorites.all():
                names_by_favorite.setdefault(favorite.id, []).append(category.name)

        rows = (
            MangaReadingProgress.objects.filter(user=user)
            .select_related("chapter", "chapter__manga")
            .order_by("chapter__number")
        )
        chapters_by_manga = {}
        works_by_id = {}
        for row in rows:
            manga = row.chapter.manga
            works_by_id[manga.id] = manga
            chapters_by_manga.setdefault(manga.id, []).append(
                {
                    "number": row.chapter.number,
                    "last_page_read": row.last_page_read,
                    "is_read": row.is_read,
                    "is_bookmarked": row.is_bookmarked,
                }
            )
        for manga_id, favorite in favorites.items():
            works_by_id.setdefault(manga_id, favorite.manga)

        # Une seule requête vers Suwayomi, quel que soit le nombre d'œuvres.
        suwayomi_ids, source_ids = {}, {}
        for manga_id, manga in works_by_id.items():
            source_id, suwayomi_id = _split_external_id(manga.external_id)
            source_ids[manga_id] = source_id
            if suwayomi_id is not None:
                suwayomi_ids[manga_id] = suwayomi_id

        portable = True
        identities = {}
        try:
            identities = _suwayomi_identities(list(suwayomi_ids.values()))
        except SuwayomiUnavailableError:
            # Le fichier reste utilisable pour restaurer CETTE instance, ce qui
            # est le cas d'usage principal. Il s'annonce simplement non portable.
            portable = False

        works = []
        for manga_id, manga in works_by_id.items():
            identity = identities.get(suwayomi_ids.get(manga_id)) or {}
            if not identity.get("url"):
                portable = False
            favorite = favorites.get(manga_id)
            works.append(
                {
                    "external_id": manga.external_id,
                    "source_id": source_ids.get(manga_id),
                    "url": identity.get("url"),
                    "title": manga.title,
                    "favorite_status": favorite.status if favorite else None,
                    "last_read_chapter": (
                        favorite.last_read_chapter if favorite else 0.0
                    ),
                    "categories": (
                        names_by_favorite.get(favorite.id, []) if favorite else []
                    ),
                    "chapters": chapters_by_manga.get(manga_id, []),
                }
            )

        return Response(
            {
                "format": FORMAT,
                "version": VERSION,
                "exported_at": timezone.now().isoformat(),
                "portable": portable,
                "categories": [
                    {"name": c.name, "position": c.position} for c in categories
                ],
                "works": works,
            }
        )
