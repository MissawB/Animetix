"""Consultation d'un profil tiers, recherche d'utilisateurs, collection."""

from django.contrib.auth.models import User  # noqa: E402
from rest_framework import permissions
from rest_framework.response import Response
from rest_framework.views import APIView

from ...models import (
    Achievement,
    CreativeFusion,
)
from ...serializers import (
    AchievementSerializer,
    CreativeFusionSerializer,
    PublicProfileSerializer,
    SocialUserSerializer,
)


class UserSearchView(APIView):
    """Recherche d'utilisateurs par pseudo."""

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        query = request.query_params.get("q", "")
        if len(query) < 2:
            return Response([])

        users = (
            User.objects.filter(username__icontains=query)
            .exclude(id=request.user.id)
            .select_related("profile")[:20]
        )
        serializer = SocialUserSerializer(users, many=True)

        # Ajouter l'info si on le suit déjà
        data = serializer.data
        following_ids = request.user.following.values_list("to_user_id", flat=True)
        for item in data:
            item["is_following"] = item["id"] in following_ids

        return Response(data)


class ProfileDetailView(APIView):
    """Récupère les détails publics d'un utilisateur."""

    permission_classes = [permissions.AllowAny]

    def get(self, request, username):
        try:
            user = User.objects.get(username=username)
            profile = user.profile
        except User.DoesNotExist:
            return Response({"error": "User not found"}, status=404)

        serializer = PublicProfileSerializer(profile, context={"request": request})
        # On ajoute les succès et les fusions récentes
        data = serializer.data
        data["achievements_count"] = user.userachievement_set.count()
        data["collection_count"] = CreativeFusion.objects.filter(creator=user).count()
        data["recent_achievements"] = AchievementSerializer(
            Achievement.objects.filter(userachievement__user=user).order_by(
                "-userachievement__unlocked_at"
            )[:5],
            many=True,
        ).data
        fusions_qs = (
            CreativeFusion.objects.filter(creator=user)
            .select_related("creator")
            .prefetch_related("likes")
        )
        data["top_fusions"] = CreativeFusionSerializer(
            fusions_qs.order_by("-likes")[:4],
            many=True,
        ).data
        data["recent_fusions"] = CreativeFusionSerializer(
            fusions_qs.order_by("-created_at")[:5],
            many=True,
        ).data
        return Response(data)


class MyCollectionView(APIView):
    """Récupère la collection de fusions de l'utilisateur connecté."""

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        fusions = (
            CreativeFusion.objects.filter(creator=request.user)
            .select_related("creator", "creator__profile", "parent")
            .prefetch_related("likes")
            .order_by("-created_at")
        )
        liked_fusions = (
            request.user.liked_fusions.all()
            .select_related("creator", "creator__profile", "parent")
            .prefetch_related("likes")
            .order_by("-created_at")
        )

        return Response(
            {
                "my_creations": CreativeFusionSerializer(fusions, many=True).data,
                "my_likes": CreativeFusionSerializer(liked_fusions, many=True).data,
            }
        )
