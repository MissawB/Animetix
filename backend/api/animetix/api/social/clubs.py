"""Clubs et evenements de club."""

from rest_framework import permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from ...models import (
    ClubEvent,
    ClubMembership,
    DiscoveryClub,
)
from ...serializers import (
    ClubEventSerializer,
    DiscoveryClubSerializer,
)
from .helpers import IsCreatorOrReadOnly


class ClubViewSet(viewsets.ModelViewSet):
    """API endpoint pour gérer les clubs de découverte."""

    serializer_class = DiscoveryClubSerializer
    permission_classes = [permissions.IsAuthenticatedOrReadOnly, IsCreatorOrReadOnly]

    def get_queryset(self):
        """
        Sécurisation IDOR & Privacy :
        - Les anonymes voient uniquement les clubs publics.
        - Les authentifiés voient les clubs publics + ceux dont ils sont membres ou créateurs.
        """
        from django.db.models import Count, Prefetch, Q  # noqa: E402

        from ...models import ClubEvent

        user = self.request.user

        # Prefetch events with participants to avoid N+1 in ClubEventSerializer
        events_qs = ClubEvent.objects.all().prefetch_related("participants")

        base_qs = (
            DiscoveryClub.objects.all()
            .select_related("creator")
            .annotate(members_count_annotated=Count("members", distinct=True))
            .prefetch_related("members", Prefetch("events", queryset=events_qs))
        )

        if user.is_authenticated:
            return base_qs.filter(
                Q(is_private=False) | Q(members=user) | Q(creator=user)
            ).distinct()
        return base_qs.filter(is_private=False)

    def get_permissions(self):
        if self.action in ["join", "leave", "trigger_event"]:
            return [permissions.IsAuthenticated()]
        return super().get_permissions()

    def perform_create(self, serializer):
        # Restriction Premium pour la création
        if self.request.user.profile.tier != "premium":
            from rest_framework.exceptions import ValidationError  # noqa: E402

            raise ValidationError("Seuls les membres Premium peuvent fonder des clubs.")

        club = serializer.save(creator=self.request.user)
        # Créateur devient automatiquement Officier
        ClubMembership.objects.create(user=self.request.user, club=club, role="Officer")

    @action(
        detail=True, methods=["post"], permission_classes=[permissions.IsAuthenticated]
    )
    def join(self, request, pk=None):
        club = self.get_object()

        # Limite de 3 clubs pour les comptes gratuits
        if (
            request.user.profile.tier == "free"
            and request.user.club_memberships.count() >= 3
        ):
            return Response(
                {"error": "Limite de 3 clubs atteinte pour les comptes gratuits."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        membership, created = ClubMembership.objects.get_or_create(
            user=request.user, club=club
        )
        if not created:
            return Response(
                {"status": "already member"}, status=status.HTTP_400_BAD_REQUEST
            )

        return Response({"status": "joined"})

    @action(
        detail=True, methods=["post"], permission_classes=[permissions.IsAuthenticated]
    )
    def leave(self, request, pk=None):
        club = self.get_object()
        ClubMembership.objects.filter(user=request.user, club=club).delete()
        return Response({"status": "left"})

    @action(
        detail=True, methods=["post"], permission_classes=[permissions.IsAuthenticated]
    )
    def trigger_event(self, request, pk=None):
        club = self.get_object()
        # Vérification si l'utilisateur est Officier
        try:
            membership = ClubMembership.objects.get(user=request.user, club=club)
            if membership.role != "Officer":
                return Response(
                    {"error": "Seuls les officiers peuvent lancer des événements."},
                    status=status.HTTP_403_FORBIDDEN,
                )
        except ClubMembership.DoesNotExist:
            return Response(
                {"error": "Vous n'êtes pas membre de ce club."},
                status=status.HTTP_403_FORBIDDEN,
            )

        # L'événement doit appartenir à CE club : sans ce contrôle, un
        # officier d'un club pouvait annoncer l'événement d'un autre.
        event = ClubEvent.objects.filter(
            id=request.data.get("event_id"), club=club
        ).first()
        if event is None:
            return Response(
                {"error": "Événement introuvable dans ce club."},
                status=status.HTTP_404_NOT_FOUND,
            )
        # Envoi DIRECT aux membres (un `group_send` WebSocket, quelques ms).
        # Il passait par une tâche Cloud Tasks : l'API est désactivée sur le
        # projet et la dépendance absente de l'image web, donc aucun membre
        # n'a jamais été prévenu en prod (mesuré le 2026-09-24).
        from animetix.tasks import trigger_club_event  # noqa: E402

        trigger_club_event(club.id, event.id, title=event.title)
        return Response({"status": "event triggered", "event_id": event.id})


class ClubEventViewSet(viewsets.ModelViewSet):
    """API endpoint pour gérer les événements de clubs."""

    serializer_class = ClubEventSerializer
    permission_classes = [permissions.IsAuthenticatedOrReadOnly]

    def get_queryset(self):
        queryset = (
            ClubEvent.objects.all()
            .prefetch_related("participants")
            .order_by("event_date")
        )
        club_id = self.request.query_params.get("club")
        if club_id:
            queryset = queryset.filter(club_id=club_id)
        return queryset

    def perform_create(self, serializer):
        club = serializer.validated_data["club"]
        try:
            membership = ClubMembership.objects.get(user=self.request.user, club=club)
            if membership.role != "Officer":
                from rest_framework.exceptions import PermissionDenied  # noqa: E402

                raise PermissionDenied(
                    "Seuls les officiers peuvent créer des événements."
                )
        except ClubMembership.DoesNotExist:
            from rest_framework.exceptions import PermissionDenied  # noqa: E402

            # Absence de ligne = flux normal traduit en 403, pas une panne à chaîner.
            raise PermissionDenied("Vous n'êtes pas membre de ce club.") from None
        serializer.save()

    @action(
        detail=True, methods=["post"], permission_classes=[permissions.IsAuthenticated]
    )
    def join(self, request, pk=None):
        event = self.get_object()
        # Vérifier si l'utilisateur est membre du club
        try:
            ClubMembership.objects.get(user=request.user, club=event.club)
        except ClubMembership.DoesNotExist:
            return Response(
                {
                    "error": "Vous devez être membre du club pour participer à cet événement."
                },
                status=status.HTTP_403_FORBIDDEN,
            )

        if request.user in event.participants.all():
            event.participants.remove(request.user)
            return Response(
                {"status": "left", "participants_count": event.participants.count()}
            )
        else:
            event.participants.add(request.user)
            return Response(
                {"status": "joined", "participants_count": event.participants.count()}
            )
