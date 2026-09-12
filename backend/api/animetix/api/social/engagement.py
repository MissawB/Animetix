"""Interactions sociales, succes, classement, notifications."""

from django.contrib.auth.models import User  # noqa: E402
from rest_framework import permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from ...models import (
    Achievement,
    Notification,
    Profile,
)
from ...serializers import (
    AchievementSerializer,
    FriendshipSerializer,
    NotificationSerializer,
)


class SocialViewSet(viewsets.ViewSet):
    permission_classes = [permissions.IsAuthenticated]

    def get_permissions(self):
        # La page Communauté est publique. Le décorateur @action ne suffit pas
        # ici car les vues sont câblées manuellement (.as_view({"get": ...})),
        # ce qui ignore ses permission_classes — on tranche donc par action.
        if self.action == "dashboard":
            return [permissions.AllowAny()]
        return super().get_permissions()

    @action(detail=False, methods=["get"])
    def dashboard(self, request):
        # Page Communauté publique : un anonyme charge le hub avec un réseau
        # vide. Le réseau personnel n'apparaît qu'une fois connecté.
        if not request.user.is_authenticated:
            return Response({"following": [], "followers": []})
        following = request.user.following.all().select_related(
            "to_user", "to_user__profile", "from_user", "from_user__profile"
        )
        followers = request.user.followers.all().select_related(
            "to_user", "to_user__profile", "from_user", "from_user__profile"
        )
        return Response(
            {
                "following": FriendshipSerializer(following, many=True).data,
                "followers": FriendshipSerializer(followers, many=True).data,
            }
        )

    @action(detail=True, methods=["post"])
    def toggle_follow(self, request, pk=None):
        try:
            target_user = User.objects.get(id=pk)
        except User.DoesNotExist:
            return Response(
                {"error": "User not found"}, status=status.HTTP_404_NOT_FOUND
            )

        if target_user == request.user:
            return Response(
                {"error": "Cannot follow yourself"}, status=status.HTTP_400_BAD_REQUEST
            )

        from ...models import Friendship  # noqa: E402

        friendship, created = Friendship.objects.get_or_create(
            from_user=request.user, to_user=target_user
        )
        if not created:
            friendship.delete()
            return Response({"status": "unfollowed"})
        else:
            return Response({"status": "followed"})


class AchievementViewSet(viewsets.ReadOnlyModelViewSet):
    # Public, read-only catalogue of achievements.
    permission_classes = [permissions.IsAuthenticatedOrReadOnly]
    queryset = Achievement.objects.all()
    serializer_class = AchievementSerializer


class LeaderboardView(APIView):
    """Calcul dynamique du classement mondial basé sur les points classés."""

    permission_classes = [permissions.AllowAny]

    def get(self, request):
        mode = request.query_params.get("mode", "ranked")  # 'ranked' or 'xp'

        if mode == "xp":
            top_profiles = Profile.objects.select_related("user").order_by("-xp")[:10]
        else:
            top_profiles = Profile.objects.select_related("user").order_by(
                "-ranked_points"
            )[:10]

        data = []
        for i, p in enumerate(top_profiles):
            avatar_url = None
            if p.avatar:
                avatar_url = request.build_absolute_uri(p.avatar.url)
            data.append(
                {
                    "position": i + 1,
                    "username": p.user.username,
                    "points": p.ranked_points if mode == "ranked" else p.xp,
                    "xp": p.xp,
                    "level": p.level,
                    "avatar": avatar_url,
                    "is_me": request.user == p.user,
                }
            )
        return Response(data)


class NotificationListView(APIView):
    """Liste des notifications de l'utilisateur."""

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        """Les 50 plus recentes, telles quelles : la page surligne les non-lues
        et propose « tout marquer lu » — c'est le POST qui marque, pas la
        lecture. (L'ancien ``.update()`` sur le queryset tranche levait
        TypeError : la page repondait 500 a chaque visite.)"""
        notifs = Notification.objects.filter(user=request.user).order_by("-created_at")[
            :50
        ]
        return Response(NotificationSerializer(notifs, many=True).data)

    def post(self, request):
        Notification.objects.filter(user=request.user, is_read=False).update(
            is_read=True
        )
        return Response({"status": "success"})


class GameplaySessionListView(APIView):
    """Liste l'historique des sessions de jeu de l'utilisateur connecté."""

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        limit = int(request.GET.get("limit", 50))
        from ...models import GameplaySession  # noqa: E402
        from ...serializers import GameplaySessionSerializer  # noqa: E402

        sessions = GameplaySession.objects.filter(user=request.user).order_by(
            "-created_at"
        )[:limit]
        return Response(GameplaySessionSerializer(sessions, many=True).data)
