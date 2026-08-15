"""Favoris manga."""

import base64

from animetix_project.logging_config import get_logger
from dependency_injector.wiring import Provide, inject
from rest_framework import permissions
from rest_framework.response import Response
from rest_framework.views import APIView

from ....containers import Container

logger = get_logger("animetix.api")

# Un corps form-encoded (ou un client qui sérialise ses booléens à la main)
# livre des chaînes : `bool("false")` vaut True, ce qui inverse silencieusement
# la demande — un « marquer non lu » deviendrait un « marquer lu ».
_FALSY_STRINGS = frozenset({"false", "0", "", "none", "null", "off", "no"})


class FavoriteMangaToggleView(APIView):
    """Permet de s'abonner / désabonner (favoris) à un manga."""

    permission_classes = [permissions.IsAuthenticated]

    @inject
    def __init__(
        self,
        suwayomi_adapter=Provide[Container.persistence.suwayomi_adapter],
        manga_service=Provide[Container.core.manga_service],
        **kwargs,
    ):
        super().__init__(**kwargs)
        self.suwayomi_adapter = suwayomi_adapter
        self.manga_service = manga_service

    def post(self, request, media_id):
        from ....models import FavoriteManga, MediaItem

        # 1. Récupération ou auto-import du manga
        try:
            manga = MediaItem.objects.get(external_id=media_id, media_type="Manga")
        except MediaItem.DoesNotExist:
            source_id = request.data.get("source_id")
            suwayomi_manga_id = request.data.get("suwayomi_manga_id")

            if not source_id or not suwayomi_manga_id:
                return Response(
                    {
                        "error": "Manga non trouvé et source_id/suwayomi_manga_id manquants pour l'import automatique."
                    },
                    status=400,
                )

            # Import automatique depuis Suwayomi
            if not self.suwayomi_adapter:
                return Response(
                    {"error": "Intégration Suwayomi non configurée."}, status=500
                )

            manga_details = self.suwayomi_adapter.get_manga_details(suwayomi_manga_id)
            if not manga_details:
                return Response(
                    {"error": "Impossible de charger les détails du manga."}, status=404
                )

            thumbnail_url = manga_details.get("thumbnailUrl")
            image_url = None
            if thumbnail_url:
                encoded_thumb = base64.b64encode(thumbnail_url.encode("utf-8")).decode(
                    "utf-8"
                )
                image_url = (
                    f"/api/v1/media/Manga/suwayomi-image/?page_url={encoded_thumb}"
                )

            manga = MediaItem.objects.create(
                external_id=media_id,
                media_type="Manga",
                title=manga_details.get("title", "Unknown Title"),
                description=manga_details.get("description", ""),
                synopsis_en=manga_details.get("description", ""),
                image_url=image_url,
                metadata={
                    "source_id": source_id,
                    "suwayomi_id": suwayomi_manga_id,
                    "author": manga_details.get("author", ""),
                    "artist": manga_details.get("artist", ""),
                    "status": manga_details.get("status", ""),
                },
            )

            # Synchronisation initiale des chapitres
            self.manga_service.get_chapters(media_id)

        # 2. Toggle or set status
        status_payload = request.data.get("status")
        if status_payload:
            if status_payload not in ["reading", "completed", "plan_to_read"]:
                return Response({"error": "Invalid status"}, status=400)
            favorite, created = FavoriteManga.objects.get_or_create(
                user=request.user, manga=manga
            )
            favorite.status = status_payload
            favorite.save()
            is_favorite = True
        else:
            favorite, created = FavoriteManga.objects.get_or_create(
                user=request.user, manga=manga
            )
            if not created:
                favorite.delete()
                is_favorite = False
            else:
                is_favorite = True

        status_val = favorite.status if is_favorite else None
        return Response(
            {"success": True, "is_favorite": is_favorite, "status": status_val}
        )

    def get(self, request, media_id):
        from ....models import FavoriteManga

        try:
            fav = FavoriteManga.objects.get(
                user=request.user, manga__external_id=media_id
            )
            return Response({"is_favorite": True, "status": fav.status})
        except FavoriteManga.DoesNotExist:
            return Response({"is_favorite": False, "status": None})


class FavoriteMangaListView(APIView):
    """Liste tous les mangas favoris de l'utilisateur."""

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        from django.db.models import Count, Exists, IntegerField, OuterRef, Q, Subquery
        from django.db.models.functions import Coalesce

        from ....models import FavoriteManga, MangaChapter, MangaReadingProgress
        from ....serializers import FavoriteMangaSerializer

        # Use a correlated subquery to avoid N+1 query per FavoriteManga in the list
        unread_chapters_subquery = (
            MangaChapter.objects.filter(
                manga=OuterRef("manga"), number__gt=OuterRef("last_read_chapter")
            )
            .values("manga")
            .annotate(count=Count("id"))
            .values("count")
        )
        read_chapters_subquery = (
            MangaChapter.objects.filter(
                manga=OuterRef("manga"),
                progress__user=OuterRef("user"),
                progress__is_read=True,
            )
            .values("manga")
            .annotate(count=Count("id"))
            .values("count")
        )
        total_chapters_subquery = (
            MangaChapter.objects.filter(manga=OuterRef("manga"))
            .values("manga")
            .annotate(count=Count("id"))
            .values("count")
        )
        # « Lecture commencée » : un chapitre entamé compte, pas seulement
        # terminé — sinon la carte n'offre aucun « Reprendre » à quelqu'un au
        # milieu du chapitre 1, là où la fiche œuvre et la popup en affichent un.
        started_subquery = MangaReadingProgress.objects.filter(
            Q(is_read=True) | Q(last_page_read__gt=0),
            user=OuterRef("user"),
            chapter__manga=OuterRef("manga"),
        )

        favorites = (
            FavoriteManga.objects.filter(user=request.user)
            .select_related("manga")
            .prefetch_related("categories")
            .annotate(
                unread_chapters_count_annotated=Coalesce(
                    Subquery(unread_chapters_subquery, output_field=IntegerField()), 0
                ),
                read_count_annotated=Coalesce(
                    Subquery(read_chapters_subquery, output_field=IntegerField()), 0
                ),
                total_chapters_annotated=Coalesce(
                    Subquery(total_chapters_subquery, output_field=IntegerField()), 0
                ),
                has_started_annotated=Exists(started_subquery),
            )
        )
        serializer = FavoriteMangaSerializer(favorites, many=True)
        return Response(serializer.data)
