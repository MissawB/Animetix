"""Connexions aux trackers tiers (AniList/MAL) et liens par oeuvre."""

from animetix_project.logging_config import get_logger
from dependency_injector.wiring import Provide, inject
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from ....containers import Container
from .helpers import _serialize_link

logger = get_logger("animetix.api")

# Un corps form-encoded (ou un client qui sérialise ses booléens à la main)
# livre des chaînes : `bool("false")` vaut True, ce qui inverse silencieusement
# la demande — un « marquer non lu » deviendrait un « marquer lu ».
_FALSY_STRINGS = frozenset({"false", "0", "", "none", "null", "off", "no"})


class TrackerConnectionListView(APIView):
    """Lists all active tracker connections of the current user."""

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        from ....models import TrackerConnection
        from ....serializers import TrackerConnectionSerializer

        connections = TrackerConnection.objects.filter(user=request.user)
        serializer = TrackerConnectionSerializer(connections, many=True)
        return Response(serializer.data)


class TrackerConnectionLinkView(APIView):
    """Links or updates a tracker connection."""

    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        from ....models import TrackerConnection

        tracker = request.data.get("tracker")
        username = request.data.get("username")
        token = request.data.get("token")

        if not tracker or not username or not token:
            return Response(
                {"error": "tracker, username and token are required"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if tracker not in ["myanimelist", "anilist"]:
            return Response(
                {"error": "invalid tracker type"}, status=status.HTTP_400_BAD_REQUEST
            )

        connection, created = TrackerConnection.objects.update_or_create(
            user=request.user,
            tracker=tracker,
            defaults={"username": username, "token": token},
        )

        return Response({"success": True, "created": created})


class TrackerConnectionUnlinkView(APIView):
    """Unlinks a tracker connection."""

    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        from ....models import TrackerConnection

        tracker = request.data.get("tracker")

        if not tracker:
            return Response(
                {"error": "tracker parameter is required"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        deleted_count, _ = TrackerConnection.objects.filter(
            user=request.user, tracker=tracker
        ).delete()

        return Response({"success": True, "deleted": deleted_count > 0})


class MangaTrackerLinksView(APIView):
    """Liaisons de l'œuvre pour l'utilisateur, en proposant celles qui manquent."""

    permission_classes = [permissions.IsAuthenticated]

    @inject
    def __init__(
        self, tracker_service=Provide[Container.core.manga_tracker_service], **kwargs
    ):
        super().__init__(**kwargs)
        self.tracker_service = tracker_service

    def get(self, request, media_id):
        from ....models import MediaItem

        if not MediaItem.objects.filter(
            external_id=media_id, media_type="Manga"
        ).exists():
            return Response(status=status.HTTP_204_NO_CONTENT)

        # Ne cherche que pour les trackers connectés encore sans liaison ; les
        # propositions déjà en base ne sont pas re-cherchées.
        self.tracker_service.suggest(request.user, media_id)
        links = self.tracker_service.list_links(request.user, media_id)
        return Response(
            {
                "links": [_serialize_link(link) for link in links],
                # Indispensable pour que l'UI distingue « aucun tracker connecté »
                # (on n'affiche rien) de « connecté mais aucune correspondance
                # trouvée » (on affiche l'invitation à chercher manuellement).
                # Sans ce champ, les deux cas donnent `links: []`.
                "connected": self.tracker_service.connected_trackers(request.user),
            }
        )


class MangaTrackerSearchView(APIView):
    """Recherche manuelle d'une correspondance chez un tracker donné."""

    permission_classes = [permissions.IsAuthenticated]

    @inject
    def __init__(
        self, tracker_service=Provide[Container.core.manga_tracker_service], **kwargs
    ):
        super().__init__(**kwargs)
        self.tracker_service = tracker_service

    def post(self, request, media_id):
        tracker = request.data.get("tracker")
        query = request.data.get("query")
        if not tracker or not query:
            return Response(
                {"error": "tracker and query are required"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        results = self.tracker_service.search(request.user, tracker, query)
        return Response({"results": results})


class MangaTrackerLinkView(APIView):
    """Confirme une liaison (proposée ou choisie manuellement)."""

    permission_classes = [permissions.IsAuthenticated]

    @inject
    def __init__(
        self, tracker_service=Provide[Container.core.manga_tracker_service], **kwargs
    ):
        super().__init__(**kwargs)
        self.tracker_service = tracker_service

    def post(self, request, media_id):
        from ....models import MangaTrackerLink

        tracker = request.data.get("tracker")
        remote_id = request.data.get("remote_id")
        if isinstance(remote_id, int):
            remote_id = str(remote_id)
        if not tracker or not isinstance(remote_id, str) or not remote_id.strip():
            return Response(
                {"error": "tracker and remote_id are required"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        remote_id = remote_id.strip()
        # Bornes des colonnes : au-delà, l'ORM lèverait (500) au lieu de
        # refuser proprement une entrée qui ne peut de toute façon désigner
        # aucune œuvre chez le tracker.
        fields = MangaTrackerLink._meta
        if len(remote_id) > fields.get_field("remote_id").max_length:
            return Response(
                {"error": "remote_id is too long"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        # Le titre distant vient du candidat cliqué : sans lui, une correction
        # manuelle produit une liaison sans nom d'œuvre, donc invérifiable.
        remote_title = request.data.get("remote_title")
        remote_title = (
            remote_title.strip()[: fields.get_field("remote_title").max_length]
            if isinstance(remote_title, str)
            else ""
        )
        link = self.tracker_service.confirm(
            request.user, media_id, tracker, remote_id, remote_title
        )
        if link is None:
            return Response(
                {"error": "Manga or tracker not found"},
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response(_serialize_link(link))


class MangaTrackerUnlinkView(APIView):
    """Supprime une liaison confirmée ou proposée."""

    permission_classes = [permissions.IsAuthenticated]

    @inject
    def __init__(
        self, tracker_service=Provide[Container.core.manga_tracker_service], **kwargs
    ):
        super().__init__(**kwargs)
        self.tracker_service = tracker_service

    def delete(self, request, media_id, tracker):
        success = self.tracker_service.unlink(request.user, media_id, tracker)
        return Response({"success": success})


class TrackerLinkListView(APIView):
    """Toutes les liaisons de l'utilisateur, tous mangas confondus (profil)."""

    permission_classes = [permissions.IsAuthenticated]

    @inject
    def __init__(
        self, tracker_service=Provide[Container.core.manga_tracker_service], **kwargs
    ):
        super().__init__(**kwargs)
        self.tracker_service = tracker_service

    def get(self, request):
        links = self.tracker_service.list_all_links(request.user)
        return Response(
            [
                {
                    **_serialize_link(link),
                    "manga_id": link.manga.external_id,
                    "manga_title": link.manga.title,
                }
                for link in links
            ]
        )
