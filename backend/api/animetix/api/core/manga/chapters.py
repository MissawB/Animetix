"""Listage, detail et synchronisation des chapitres."""

from adapters.persistence.suwayomi_adapter import SuwayomiUnavailableError
from animetix_project.logging_config import get_logger
from dependency_injector.wiring import Provide, inject
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from ....containers import Container
from ....serializers import MangaChapterSerializer
from ....services.tracker_sync import push_manga_progress_to_trackers
from ..suwayomi import suwayomi_unreachable_response

logger = get_logger("animetix.api")

# Un corps form-encoded (ou un client qui sérialise ses booléens à la main)
# livre des chaînes : `bool("false")` vaut True, ce qui inverse silencieusement
# la demande — un « marquer non lu » deviendrait un « marquer lu ».
_FALSY_STRINGS = frozenset({"false", "0", "", "none", "null", "off", "no"})


class MangaChapterListView(APIView):
    """Liste des chapitres d'un manga."""

    permission_classes = [permissions.AllowAny]

    @inject
    def __init__(self, manga_service=Provide[Container.core.manga_service], **kwargs):
        super().__init__(**kwargs)
        self.manga_service = manga_service

    def get(self, request, media_id):
        try:
            chapters = self.manga_service.get_chapters(media_id)
        except SuwayomiUnavailableError:
            return suwayomi_unreachable_response(request)
        serializer = MangaChapterSerializer(chapters, many=True)
        return Response(serializer.data)


class MangaChapterDetailView(APIView):
    """Détails d'un chapitre (incluant les pages)."""

    permission_classes = [permissions.AllowAny]

    @inject
    def __init__(self, manga_service=Provide[Container.core.manga_service], **kwargs):
        super().__init__(**kwargs)
        self.manga_service = manga_service

    def get(self, request, media_id, chapter_number):
        # Suwayomi injoignable != chapitre inexistant : sans ce garde-fou la vue
        # renvoyait une 500 opaque, que le lecteur traduisait en « chapitre
        # indisponible hors-ligne » — message trompeur pour un serveur éteint.
        try:
            chapter = self.manga_service.get_chapter_details(
                media_id, float(chapter_number)
            )
        except SuwayomiUnavailableError:
            return suwayomi_unreachable_response(request)

        if chapter:
            serializer = MangaChapterSerializer(chapter)
            return Response(serializer.data)
        return Response(
            {"error": "Chapter not found"}, status=status.HTTP_404_NOT_FOUND
        )


class MangaChapterSyncView(APIView):
    """Synchronizes manga progress to linked third-party trackers (AniList, MyAnimeList)."""

    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, media_id, chapter_number):
        from ....models import FavoriteManga, MangaChapter, MediaItem

        # 1. Fetch the manga
        try:
            manga = MediaItem.objects.get(external_id=media_id, media_type="Manga")
        except MediaItem.DoesNotExist:
            return Response(
                {"error": "Manga not found"}, status=status.HTTP_404_NOT_FOUND
            )

        # Parse chapter number
        try:
            progress = int(float(chapter_number))
            progress_float = float(chapter_number)
        except (ValueError, TypeError):
            return Response(
                {"error": "Invalid chapter number format"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # 1.5 Update or create FavoriteManga record and handle auto-transitions
        favorite, created = FavoriteManga.objects.get_or_create(
            user=request.user, manga=manga
        )
        favorite.last_read_chapter = max(favorite.last_read_chapter, progress_float)

        # Check if there are any chapters with a number strictly greater than progress_float
        has_future_chapters = MangaChapter.objects.filter(
            manga=manga, number__gt=progress_float
        ).exists()

        if not has_future_chapters:
            favorite.status = "completed"
        elif favorite.status == "plan_to_read":
            favorite.status = "reading"

        favorite.save()

        results = push_manga_progress_to_trackers(
            request.user, manga, media_id, progress
        )
        if not results:
            return Response({"success": True, "message": "No trackers connected."})
        return Response({"success": True, "results": results})
