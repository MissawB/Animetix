"""Export et import de la bibliothèque manga d'un utilisateur.

À ne pas confondre avec `createBackup` de Suwayomi, que le TODO nommait : la
bibliothèque de Suwayomi est VIDE ici et le restera, cette application ne
l'alimente jamais — elle s'en sert comme proxy de sources. Ce qu'on sauvegarde,
c'est la bibliothèque de l'utilisateur dans la base de l'application.
"""

from adapters.persistence.suwayomi_adapter import SuwayomiUnavailableError
from django.utils import timezone
from rest_framework import permissions, status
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


class LibraryImportView(APIView):
    """Restaure une bibliothèque exportée.

    Fusionne et ne recule jamais : aucune suppression, et chaque valeur ne peut
    qu'avancer. C'est ce qui rend l'import rejouable sans dégât, et évite de
    devoir demander « remplacer ou fusionner ? ».
    """

    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        from animetix.models import MediaItem

        payload = request.data or {}
        if payload.get("format") != FORMAT:
            return Response(
                {
                    "error": "unknown_format",
                    "message": "Ce fichier n'est pas un export Animetix.",
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        version = payload.get("version")
        if not isinstance(version, int) or version > VERSION:
            # Version supérieure à celle qu'on sait lire : on refuse franchement
            # plutôt que d'interpréter à moitié un format qu'on ne connaît pas.
            return Response(
                {
                    "error": "unsupported_version",
                    "message": "Ce fichier vient d'une version plus récente.",
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        user = request.user
        works = payload.get("works") or []

        # Une seule requête Suwayomi pour tout le lot : on ne résout par identité
        # portable que ce que l'external_id local n'a pas déjà trouvé.
        known = {
            m.external_id: m
            for m in MediaItem.objects.filter(
                external_id__in=[w.get("external_id") for w in works],
                media_type="Manga",
            )
        }
        unresolved = [w for w in works if w.get("external_id") not in known]
        by_identity = {}
        if unresolved:
            local = MediaItem.objects.filter(
                media_type="Manga", external_id__startswith="suwayomi:"
            )
            local_ids = {}
            for manga in local:
                source_id, suwayomi_id = _split_external_id(manga.external_id)
                if suwayomi_id is not None:
                    local_ids[suwayomi_id] = (source_id, manga)
            try:
                identities = _suwayomi_identities(list(local_ids.keys()))
            except SuwayomiUnavailableError:
                identities = {}
            for suwayomi_id, (source_id, manga) in local_ids.items():
                identity = identities.get(suwayomi_id) or {}
                if identity.get("url"):
                    by_identity[(source_id, identity["url"])] = manga

        categories = self._ensure_categories(
            user, payload.get("categories") or [], works
        )

        applied, skipped = 0, []
        for work in works:
            manga = known.get(work.get("external_id")) or by_identity.get(
                (work.get("source_id"), work.get("url"))
            )
            if manga is None:
                # Jamais de rattachement par titre : une progression posée sur la
                # mauvaise œuvre est pire que pas de restauration du tout.
                skipped.append(
                    {"title": work.get("title") or "?", "reason": "unresolved"}
                )
                continue
            self._apply_work(user, manga, work, categories)
            applied += 1

        return Response({"applied": applied, "skipped": skipped})

    def _ensure_categories(self, user, declared, works):
        """Crée les catégories manquantes, réutilise les existantes. Les noms
        cités par les œuvres comptent autant que la liste déclarée : un fichier
        peut référencer une catégorie que la liste a oubliée."""
        from animetix.models import MangaCategory

        wanted = {
            c.get("name"): c.get("position", 0) for c in declared if c.get("name")
        }
        for work in works:
            for name in work.get("categories") or []:
                wanted.setdefault(name, 0)
        existing = {
            c.name: c for c in MangaCategory.objects.filter(user=user, name__in=wanted)
        }
        for name, position in wanted.items():
            if name not in existing:
                existing[name] = MangaCategory.objects.create(
                    user=user, name=name, position=position
                )
        return existing

    def _apply_work(self, user, manga, work, categories):
        from animetix.models import FavoriteManga, MangaChapter, MangaReadingProgress

        status_value = work.get("favorite_status")
        if status_value:
            favorite, _ = FavoriteManga.objects.get_or_create(
                user=user, manga=manga, defaults={"status": status_value}
            )
            # `last_read_chapter` ne recule pas non plus.
            highest = max(
                favorite.last_read_chapter, work.get("last_read_chapter") or 0.0
            )
            if highest != favorite.last_read_chapter:
                favorite.last_read_chapter = highest
                favorite.save(update_fields=["last_read_chapter"])
            # Les catégories pointent vers le FAVORI : il doit exister d'abord.
            for name in work.get("categories") or []:
                category = categories.get(name)
                if category:
                    category.favorites.add(favorite)

        numbers = {c.get("number"): c for c in work.get("chapters") or []}
        if not numbers:
            return
        for chapter in MangaChapter.objects.filter(
            manga=manga, number__in=numbers.keys()
        ):
            wanted = numbers[chapter.number]
            row, _ = MangaReadingProgress.objects.get_or_create(
                user=user, chapter=chapter
            )
            row.last_page_read = max(
                row.last_page_read, wanted.get("last_page_read") or 0
            )
            row.is_read = row.is_read or bool(wanted.get("is_read"))
            row.is_bookmarked = row.is_bookmarked or bool(wanted.get("is_bookmarked"))
            row.save(update_fields=["last_page_read", "is_read", "is_bookmarked"])
