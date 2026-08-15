"""Fusions creatives partagees (monte dans games_urls)."""

from rest_framework import permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from ...models import (
    CreativeFusion,
)
from ...serializers import (
    CreativeFusionSerializer,
)
from .helpers import IsCreatorOrReadOnly


class CreativeFusionViewSet(viewsets.ModelViewSet):
    """API endpoint pour visualiser, créer, liker et remixer des fusions créatives."""

    serializer_class = CreativeFusionSerializer
    permission_classes = [permissions.IsAuthenticatedOrReadOnly, IsCreatorOrReadOnly]

    def perform_create(self, serializer):
        """Assigne automatiquement le créateur à l'utilisateur connecté."""
        serializer.save(creator=self.request.user)

    def get_queryset(self):
        """
        Prévention IDOR : Un utilisateur ne peut voir que les fusions publiques
        ou ses propres fusions privées.
        """
        from django.db.models import Q  # noqa: E402

        user = self.request.user

        # Base : select_related and prefetch_related to avoid N+1 queries
        base_qs = (
            CreativeFusion.objects.all()
            .select_related("creator", "creator__profile", "parent")
            .prefetch_related("likes")
            .order_by("-created_at")
        )

        if user.is_authenticated:
            # L'utilisateur voit les fusions publiques ET ses propres fusions
            return base_qs.filter(Q(is_public=True) | Q(creator=user))
        else:
            # Un anonyme ne voit que les fusions publiques
            return base_qs.filter(is_public=True)

    @action(
        detail=True, methods=["post"], permission_classes=[permissions.IsAuthenticated]
    )
    def like(self, request, pk=None):
        fusion = (
            self.get_object()
        )  # get_object utilise get_queryset, la sécurité IDOR est donc automatique
        if request.user in fusion.likes.all():
            fusion.likes.remove(request.user)
            return Response({"status": "unliked", "likes_count": fusion.likes.count()})
        else:
            fusion.likes.add(request.user)
            return Response({"status": "liked", "likes_count": fusion.likes.count()})

    @action(
        detail=True, methods=["post"], permission_classes=[permissions.IsAuthenticated]
    )
    def remix(self, request, pk=None):
        parent = self.get_object()  # Sécurité IDOR automatique via get_queryset()
        remix = CreativeFusion.objects.create(
            title_a=parent.title_a,
            title_b=parent.title_b,
            media_type_a=parent.media_type_a,
            media_type_b=parent.media_type_b,
            chaos_level=request.data.get("chaos_level", parent.chaos_level),
            universe_balance=request.data.get(
                "universe_balance", parent.universe_balance
            ),
            art_style=request.data.get("art_style", parent.art_style),
            creator=request.user,
            parent=parent,
            scenario_text="Remix en cours...",
            is_public=request.data.get("is_public", True),
        )
        serializer = self.get_serializer(remix)
        return Response(serializer.data, status=status.HTTP_201_CREATED)
