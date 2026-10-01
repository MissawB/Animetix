from core.utils.security import sanitize_html_content
from django.contrib.auth.models import User
from rest_framework import serializers

from ..models import (
    ClubEvent,
    ClubMembership,
    DiscoveryClub,
    Friendship,
    Notification,
    Profile,
    SupportTicket,
    TrackerConnection,
)


class TrackerConnectionSerializer(serializers.ModelSerializer):
    class Meta:
        model = TrackerConnection
        fields = ["id", "tracker", "username", "created_at"]


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ["id", "username", "email"]


class UserAdminSerializer(serializers.ModelSerializer):
    level = serializers.IntegerField(source="profile.level", read_only=True)
    tier = serializers.CharField(source="profile.tier", read_only=True)

    class Meta:
        model = User
        fields = [
            "id",
            "username",
            "email",
            "is_staff",
            "is_active",
            "date_joined",
            "level",
            "tier",
        ]
        read_only_fields = ["date_joined"]


class ProfileSerializer(serializers.ModelSerializer):
    user = UserSerializer(read_only=True)
    rank = serializers.ReadOnlyField()
    level = serializers.IntegerField(read_only=True)
    level_title = serializers.CharField(read_only=True)
    level_xp_progress = serializers.FloatField(read_only=True)
    has_api_key = serializers.SerializerMethodField()
    avatar = serializers.SerializerMethodField()

    class Meta:
        model = Profile
        fields = [
            "id",
            "user",
            "xp",
            "level",
            "level_title",
            "level_xp_progress",
            "current_streak",
            "max_streak",
            "last_win_date",
            "total_wins",
            "total_games",
            "ranked_points",
            "ranked_max_points",
            "rank",
            "unlocked_badges",
            "custom_username_color",
            "avatar",
            "tier",
            "wallet_balance",
            "personalization_settings",
            "has_api_key",
        ]

    def get_has_api_key(self, obj):
        return bool(obj.api_key_hash)

    def get_avatar(self, obj):
        if not obj.avatar:
            return None
        url = obj.avatar.url
        request = self.context.get("request")
        return request.build_absolute_uri(url) if request else url


class PublicProfileSerializer(ProfileSerializer):
    """Le profil tel que n'importe qui peut le voir : ce que la page profil
    affiche, rien de plus. Ni e-mail (le `user` imbrique de ProfileSerializer
    le porte), ni solde, ni palier d'abonnement, ni existence d'une cle API,
    ni reglages — ces champs ne sortent que par /auth/me/ et /profiles/me/."""

    username = serializers.CharField(source="user.username", read_only=True)

    class Meta(ProfileSerializer.Meta):
        fields = [
            "id",
            "username",
            "xp",
            "level",
            "level_title",
            "level_xp_progress",
            "current_streak",
            "max_streak",
            "total_wins",
            "total_games",
            "ranked_points",
            "ranked_max_points",
            "rank",
            "unlocked_badges",
            "custom_username_color",
            "avatar",
        ]


class NotificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Notification
        fields = "__all__"


class FriendshipSerializer(serializers.ModelSerializer):
    username = serializers.CharField(source="to_user.username", read_only=True)
    level = serializers.IntegerField(source="to_user.profile.level", read_only=True)

    class Meta:
        model = Friendship
        fields = ["id", "to_user", "username", "level", "created_at"]


class SocialUserSerializer(serializers.ModelSerializer):
    level = serializers.IntegerField(source="profile.level", read_only=True)

    class Meta:
        model = User
        fields = ["id", "username", "level"]


class ClubMembershipSerializer(serializers.ModelSerializer):
    username = serializers.ReadOnlyField(source="user.username")

    class Meta:
        model = ClubMembership
        fields = ["id", "user", "username", "role", "joined_at"]


class ClubEventSerializer(serializers.ModelSerializer):
    participants_count = serializers.SerializerMethodField()
    is_participant = serializers.SerializerMethodField()

    class Meta:
        model = ClubEvent
        fields = [
            "id",
            "club",
            "title",
            "description",
            "event_date",
            "created_at",
            "participants_count",
            "is_participant",
        ]

    def get_participants_count(self, obj) -> int:
        if hasattr(obj, "participants_count_annotated"):
            return obj.participants_count_annotated
        if (
            hasattr(obj, "_prefetched_objects_cache")
            and "participants" in obj._prefetched_objects_cache
        ):
            return len(obj.participants.all())
        return obj.participants.count()

    def get_is_participant(self, obj):
        user = self.context["request"].user if "request" in self.context else None
        if user and user.is_authenticated:
            if (
                hasattr(obj, "_prefetched_objects_cache")
                and "participants" in obj._prefetched_objects_cache
            ):
                return user in obj.participants.all()
            return obj.participants.filter(id=user.id).exists()
        return False


class DiscoveryClubSerializer(serializers.ModelSerializer):
    creator_name = serializers.ReadOnlyField(source="creator.username")
    members_count = serializers.SerializerMethodField()
    events = ClubEventSerializer(many=True, read_only=True)
    # Le rôle du visiteur dans ce club (« Officer », « Member ») ou None :
    # la page n'affiche le bouton de lancement d'événement qu'aux officiers.
    my_role = serializers.SerializerMethodField()

    class Meta:
        model = DiscoveryClub
        fields = [
            "id",
            "name",
            "description",
            "theme",
            "creator",
            "creator_name",
            "members_count",
            "image_url",
            "is_private",
            "events",
            "my_role",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["creator"]

    def get_my_role(self, obj) -> str | None:
        request = self.context.get("request")
        user = getattr(request, "user", None)
        if not user or not user.is_authenticated:
            return None
        if hasattr(obj, "my_role_annotated"):
            return obj.my_role_annotated
        membership = ClubMembership.objects.filter(user=user, club=obj).first()
        return membership.role if membership else None

    def get_members_count(self, obj) -> int:
        if hasattr(obj, "members_count_annotated"):
            return obj.members_count_annotated
        return obj.members.count()

    def to_representation(self, instance):
        ret = super().to_representation(instance)
        if ret.get("description"):
            ret["description"] = sanitize_html_content(ret["description"])
        if ret.get("name"):
            ret["name"] = sanitize_html_content(ret["name"])
        return ret


class LoginSerializer(serializers.Serializer):
    username = serializers.CharField()
    password = serializers.CharField(write_only=True)


class RegisterSerializer(serializers.Serializer):
    username = serializers.CharField()
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True)


class SupportTicketSerializer(serializers.ModelSerializer):
    """Le contrat que `SupportDashboardPage` consomme deja.

    `SupportTicket` existait en base depuis longtemps ; c'est le serialiseur, la
    vue et les routes qui manquaient -- le routeur n'avait pas une seule route
    contenant « tickets » (mesure du 2026-09-10).

    `feedback_score` est rendu MEME quand il est nul, et jamais omis : la page
    teste `feedback_score !== null`, donc un champ absent (`undefined` cote JS)
    afficherait « SIGNAL NEGATIF » sur un ticket que personne n'a note.

    `response`, `status` et `feedback_score` sont en lecture seule : ils
    decrivent le traitement du ticket, pas la demande. Un utilisateur ne se
    repond pas a lui-meme, ne se resout pas son propre ticket, et ne pose son
    score que par l'action `rate`, qui verifie qu'une reponse existe.
    """

    class Meta:
        model = SupportTicket
        fields = [
            "id",
            "subject",
            "query",
            "response",
            "status",
            "feedback_score",
            "created_at",
        ]
        read_only_fields = ["response", "status", "feedback_score", "created_at"]

    def to_representation(self, instance):
        ret = super().to_representation(instance)
        # Meme traitement que les autres textes libres de ce module : le sujet et
        # la demande sont saisis par l'utilisateur et relus par le staff.
        for cle in ("subject", "query"):
            if ret.get(cle):
                ret[cle] = sanitize_html_content(ret[cle])
        return ret
