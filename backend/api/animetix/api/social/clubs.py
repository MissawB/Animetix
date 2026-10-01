"""Clubs et evenements de club."""

from datetime import timedelta

from django.utils import timezone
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

# Adhésions à des clubs : au plus JOINS_PER_WINDOW par JOIN_WINDOW_DAYS jours.
JOINS_PER_WINDOW = 3
JOIN_WINDOW_DAYS = 7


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
        from django.db.models import (  # noqa: E402
            Count,
            OuterRef,
            Prefetch,
            Q,
            Subquery,
        )

        from ...models import ClubEvent, ClubMembership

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
            # Le rôle du visiteur en une sous-requête : lu club par club dans
            # le sérialiseur, il coûtait une requête par club de la liste.
            base_qs = base_qs.annotate(
                my_role_annotated=Subquery(
                    ClubMembership.objects.filter(
                        club=OuterRef("pk"), user=user
                    ).values("role")[:1]
                )
            )
            return base_qs.filter(
                Q(is_private=False) | Q(members=user) | Q(creator=user)
            ).distinct()
        return base_qs.filter(is_private=False)

    def get_permissions(self):
        if self.action in ["join", "leave", "trigger_event"]:
            return [permissions.IsAuthenticated()]
        return super().get_permissions()

    def perform_create(self, serializer):
        # Tout membre connecté peut fonder un club. La restriction « Premium »
        # a survécu à la suppression de l'offre : la page proposait la création
        # à tous et le serveur la refusait à tous (prod sans aucun club, vu le
        # 2026-09-25).
        club = serializer.save(creator=self.request.user)
        # Créateur devient automatiquement Officier
        ClubMembership.objects.create(user=self.request.user, club=club, role="Officer")

    @action(
        detail=True, methods=["post"], permission_classes=[permissions.IsAuthenticated]
    )
    def join(self, request, pk=None):
        club = self.get_object()

        # 3 adhésions par membre sur 7 jours glissants (décision du 2026-09-25 ;
        # c'était « 3 clubs au total pour les comptes gratuits », un reste de
        # l'offre Premium retirée). Les clubs qu'on a fondés ne comptent pas.
        since = timezone.now() - timedelta(days=JOIN_WINDOW_DAYS)
        recent = (
            request.user.club_memberships.filter(joined_at__gte=since)
            .exclude(club__creator=request.user)
            .count()
        )
        if recent >= JOINS_PER_WINDOW:
            return Response(
                {
                    "error": (
                        f"Vous avez déjà rejoint {JOINS_PER_WINDOW} clubs cette "
                        "semaine. Réessayez dans quelques jours."
                    ),
                    "code": "weekly_join_limit",
                },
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
