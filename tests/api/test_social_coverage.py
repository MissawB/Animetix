"""Coverage-focused tests for ``animetix.api.social`` DRF views.

These hit the real URL routing + ORM (``django_db``) so the heavy
club/feed/friend model interactions are genuinely exercised. External
side-effects (the club-event task queue) are mocked. The throttle cache is
forced to local memory because CI sets REDIS_URL, which would otherwise make
DRF throttling connect to a real redis instance.
"""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from animetix.models import (
    Achievement,
    ClubEvent,
    ClubMembership,
    CreativeFusion,
    DiscoveryClub,
    Friendship,
    GameplaySession,
    Notification,
    UserAchievement,
)
from django.contrib.auth.models import User
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

LOCMEM_CACHE = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "social-coverage",
    }
}

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _locmem_cache():
    """Force LocMem cache so DRF throttling does not hit redis (CI sets REDIS_URL)."""
    with override_settings(CACHES=LOCMEM_CACHE):
        yield


@pytest.fixture
def user(db):
    return User.objects.create_user(username="alice", password="password")


@pytest.fixture
def other_user(db):
    return User.objects.create_user(username="bob", password="password")


@pytest.fixture
def auth_client(api_client, user):
    api_client.force_authenticate(user=user)
    return api_client


def _make_premium(u):
    u.profile.tier = "premium"
    u.profile.save()


# ==========================================================================
# ClubViewSet
# ==========================================================================
def test_club_list_only_public_and_member(auth_client, user, other_user):
    public = DiscoveryClub.objects.create(
        name="Public", description="d", creator=other_user, is_private=False
    )
    DiscoveryClub.objects.create(
        name="SecretBob", description="d", creator=other_user, is_private=True
    )
    mine = DiscoveryClub.objects.create(
        name="MinePrivate", description="d", creator=user, is_private=True
    )
    resp = auth_client.get(reverse("api-clubs"))
    assert resp.status_code == 200
    names = (
        {c["name"] for c in resp.data["results"]}
        if isinstance(resp.data, dict)
        else {c["name"] for c in resp.data}
    )
    assert public.name in names
    assert mine.name in names
    assert "SecretBob" not in names


def test_club_create_open_to_every_member(auth_client):
    # Premium n'existe plus sur le site (2026-09-25).
    resp = auth_client.post(
        reverse("api-clubs"), {"name": "FreeClub", "description": "x"}, format="json"
    )
    assert resp.status_code == 201


def test_club_create_premium_success_makes_officer(auth_client, user):
    _make_premium(user)
    resp = auth_client.post(
        reverse("api-clubs"), {"name": "ProClub", "description": "x"}, format="json"
    )
    assert resp.status_code == 201
    club = DiscoveryClub.objects.get(name="ProClub")
    assert ClubMembership.objects.get(user=user, club=club).role == "Officer"


def test_club_join_success(auth_client, user, other_user):
    club = DiscoveryClub.objects.create(
        name="JoinMe", description="d", creator=other_user
    )
    resp = auth_client.post(reverse("api-club-join", args=[club.id]))
    assert resp.status_code == 200
    assert resp.data["status"] == "joined"
    assert ClubMembership.objects.filter(user=user, club=club).exists()


def test_club_join_already_member(auth_client, user, other_user):
    club = DiscoveryClub.objects.create(name="Dup", description="d", creator=other_user)
    ClubMembership.objects.create(user=user, club=club)
    resp = auth_client.post(reverse("api-club-join", args=[club.id]))
    assert resp.status_code == 400
    assert resp.data["status"] == "already member"


def test_club_join_weekly_limit(auth_client, user, other_user):
    # 3 adhésions par semaine glissante (2026-09-25)
    for i in range(3):
        c = DiscoveryClub.objects.create(
            name=f"C{i}", description="d", creator=other_user
        )
        ClubMembership.objects.create(user=user, club=c)
    target = DiscoveryClub.objects.create(
        name="Fourth", description="d", creator=other_user
    )
    resp = auth_client.post(reverse("api-club-join", args=[target.id]))
    assert resp.status_code == 400
    assert resp.data["code"] == "weekly_join_limit"


def test_club_leave(auth_client, user, other_user):
    club = DiscoveryClub.objects.create(
        name="LeaveMe", description="d", creator=other_user
    )
    ClubMembership.objects.create(user=user, club=club)
    resp = auth_client.post(reverse("api-club-leave", args=[club.id]))
    assert resp.status_code == 200
    assert resp.data["status"] == "left"
    assert not ClubMembership.objects.filter(user=user, club=club).exists()


# ``trigger_event`` has no URL route registered, so we dispatch the viewset
# action directly via APIRequestFactory (real view, real ORM, real permissions).
def _dispatch_club_action(action_map, user, club_id, data=None):
    from animetix.api.social import ClubViewSet
    from rest_framework.test import APIRequestFactory, force_authenticate

    factory = APIRequestFactory()
    request = factory.post("/", data or {}, format="json")
    force_authenticate(request, user=user)
    view = ClubViewSet.as_view(action_map)
    return view(request, pk=club_id)


def test_club_trigger_event_officer(user):
    club = DiscoveryClub.objects.create(name="TrigClub", description="d", creator=user)
    ClubMembership.objects.create(user=user, club=club, role="Officer")
    event = ClubEvent.objects.create(
        club=club, title="Quiz du vendredi", description="d", event_date=timezone.now()
    )
    # Envoi DIRECT aux membres depuis le 2026-09-24 : la mise en file Cloud
    # Tasks n'a jamais tourné en prod, aucun membre n'était prévenu.
    layer = MagicMock()
    layer.group_send = AsyncMock()
    with (
        patch("animetix.tasks_client.enqueue_task") as mock_task,
        patch("channels.layers.get_channel_layer", return_value=layer),
    ):
        resp = _dispatch_club_action(
            {"post": "trigger_event"}, user, club.id, {"event_id": event.id}
        )
    assert resp.status_code == 200
    assert resp.data["status"] == "event triggered"
    mock_task.assert_not_called()
    layer.group_send.assert_called_once()
    group, message = layer.group_send.call_args.args
    assert group == f"club_{club.id}" and message["event_id"] == event.id
    assert message["title"] == "Quiz du vendredi"
    assert "Quiz du vendredi" in message["message"]


def test_club_trigger_event_refuses_another_clubs_event(user, other_user):
    """Un officier ne peut pas annoncer l'événement d'un autre club."""
    mine = DiscoveryClub.objects.create(name="Mine", description="d", creator=user)
    ClubMembership.objects.create(user=user, club=mine, role="Officer")
    theirs = DiscoveryClub.objects.create(
        name="Theirs", description="d", creator=other_user
    )
    foreign = ClubEvent.objects.create(
        club=theirs, title="Pas le mien", description="d", event_date=timezone.now()
    )
    layer = MagicMock()
    layer.group_send = AsyncMock()
    with patch("channels.layers.get_channel_layer", return_value=layer):
        resp = _dispatch_club_action(
            {"post": "trigger_event"}, user, mine.id, {"event_id": foreign.id}
        )
    assert resp.status_code == 404
    layer.group_send.assert_not_called()


def test_the_trigger_event_route_exists(user):
    """L'action n'avait aucune URL avant le 2026-09-25."""
    club = DiscoveryClub.objects.create(name="Routed", description="d", creator=user)
    assert reverse("api-club-trigger-event", kwargs={"pk": club.id}).endswith(
        f"/clubs/{club.id}/trigger_event/"
    )


def test_the_club_tells_the_visitor_their_role(user, other_user):
    from animetix.serializers.social import DiscoveryClubSerializer
    from rest_framework.test import APIRequestFactory

    club = DiscoveryClub.objects.create(name="Roles", description="d", creator=user)
    ClubMembership.objects.create(user=user, club=club, role="Officer")
    request = APIRequestFactory().get("/")
    request.user = user
    assert (
        DiscoveryClubSerializer(club, context={"request": request}).data["my_role"]
        == "Officer"
    )
    request.user = other_user
    assert (
        DiscoveryClubSerializer(club, context={"request": request}).data["my_role"]
        is None
    )


def test_club_trigger_event_non_officer(user):
    club = DiscoveryClub.objects.create(name="NoTrig", description="d", creator=user)
    ClubMembership.objects.create(user=user, club=club, role="Member")
    resp = _dispatch_club_action({"post": "trigger_event"}, user, club.id)
    assert resp.status_code == 403


def test_club_trigger_event_not_member(user, other_user):
    club = DiscoveryClub.objects.create(
        name="StrangerClub", description="d", creator=other_user
    )
    resp = _dispatch_club_action({"post": "trigger_event"}, user, club.id)
    assert resp.status_code == 403


# ==========================================================================
# ProfileViewSet actions
# ==========================================================================
def _profile_action(name):
    return "/api/v1/" + name  # profiles router path resolved below


def test_profile_me(auth_client, user):
    resp = auth_client.get("/api/v1/profiles/me/")
    assert resp.status_code == 200
    assert resp.data["user"]["username"] == "alice"


def test_profile_update_personalization_valid(auth_client, user):
    resp = auth_client.post(
        "/api/v1/profiles/update_personalization/",
        # Shape courant (hyper-personnalisation par archétype), cf. PersonalizationSchema.
        {
            "mode": "manual",
            "manual_archetype": "strategist",
            "intensity_multiplier": 1.5,
        },
        format="json",
    )
    assert resp.status_code == 200
    assert resp.data["settings"]["mode"] == "manual"


def test_profile_update_personalization_invalid(auth_client):
    resp = auth_client.post(
        "/api/v1/profiles/update_personalization/",
        {"mode": "rainbow"},  # échoue le pattern ^(auto|manual)$
        format="json",
    )
    assert resp.status_code == 400
    assert "details" in resp.data


def test_profile_update_settings_tier(auth_client, user):
    resp = auth_client.patch(
        "/api/v1/profiles/update_settings/", {"tier": "premium"}, format="json"
    )
    assert resp.status_code == 200
    assert resp.data["tier"] == "premium"


def test_profile_update_settings_color_without_sponsor(auth_client):
    resp = auth_client.patch(
        "/api/v1/profiles/update_settings/",
        {"custom_username_color": "#FFD700"},
        format="json",
    )
    assert resp.status_code == 403


def test_profile_update_settings_color_with_sponsor_valid(auth_client, user):
    user.profile.unlocked_badges = ["Sponsor Or"]
    user.profile.save()
    resp = auth_client.patch(
        "/api/v1/profiles/update_settings/",
        {"custom_username_color": "#FFD700"},
        format="json",
    )
    assert resp.status_code == 200
    assert resp.data["custom_username_color"] == "#FFD700"


def test_profile_update_settings_color_with_sponsor_invalid(auth_client, user):
    user.profile.unlocked_badges = ["Sponsor Or"]
    user.profile.save()
    resp = auth_client.patch(
        "/api/v1/profiles/update_settings/",
        {"custom_username_color": "notacolor"},
        format="json",
    )
    assert resp.status_code == 400


def test_profile_update_settings_username_renames_user(auth_client, user):
    resp = auth_client.patch(
        "/api/v1/profiles/update_settings/",
        {"username": "alice_new"},
        format="json",
    )
    assert resp.status_code == 200
    assert resp.data["username"] == "alice_new"
    user.refresh_from_db()
    assert user.username == "alice_new"


def test_profile_update_settings_username_taken_case_insensitive(
    auth_client, user, other_user
):
    resp = auth_client.patch(
        "/api/v1/profiles/update_settings/",
        {"username": "BOB"},
        format="json",
    )
    assert resp.status_code == 409
    user.refresh_from_db()
    assert user.username == "alice"


def test_profile_update_settings_username_invalid_chars(auth_client, user):
    resp = auth_client.patch(
        "/api/v1/profiles/update_settings/",
        {"username": "al ice!"},
        format="json",
    )
    assert resp.status_code == 400
    user.refresh_from_db()
    assert user.username == "alice"


def test_profile_update_settings_username_too_short(auth_client, user):
    resp = auth_client.patch(
        "/api/v1/profiles/update_settings/",
        {"username": "  ab  "},
        format="json",
    )
    assert resp.status_code == 400
    user.refresh_from_db()
    assert user.username == "alice"


def test_profile_claim_donation(auth_client, user):
    resp = auth_client.post("/api/v1/profiles/claim_donation/", {}, format="json")
    assert resp.status_code == 200
    user.profile.refresh_from_db()
    assert "Sponsor Or" in user.profile.unlocked_badges
    assert user.profile.custom_username_color == "#FFD700"


def test_profile_refill_quota(auth_client, user):
    from animetix.models import AITokenUsage, WalletTransaction

    AITokenUsage.objects.create(user=user, engine="gemini", total_tokens=10)
    before = user.profile.wallet_balance
    resp = auth_client.post("/api/v1/profiles/refill_quota/", {}, format="json")
    assert resp.status_code == 200
    assert resp.data["new_balance"] == before + 1000
    assert WalletTransaction.objects.filter(
        user=user, transaction_type="daily_grant"
    ).exists()


def test_profile_generate_and_revoke_api_key(auth_client, user):
    resp = auth_client.post("/api/v1/profiles/generate_api_key/", {}, format="json")
    assert resp.status_code == 200
    assert resp.data["api_key"].startswith("atx_")
    user.profile.refresh_from_db()
    assert user.profile.api_key_hash is not None

    resp2 = auth_client.post("/api/v1/profiles/revoke_api_key/", {}, format="json")
    assert resp2.status_code == 200
    assert resp2.data["status"] == "revoked"
    user.profile.refresh_from_db()
    assert user.profile.api_key_hash is None


# ==========================================================================
# UserSearchView
# ==========================================================================
def test_user_search_too_short(auth_client):
    resp = auth_client.get(reverse("api_user_search"), {"q": "a"})
    assert resp.status_code == 200
    assert resp.data == []


def test_user_search_results_with_following_flag(auth_client, user, other_user):
    Friendship.objects.create(from_user=user, to_user=other_user)
    resp = auth_client.get(reverse("api_user_search"), {"q": "bob"})
    assert resp.status_code == 200
    assert len(resp.data) == 1
    assert resp.data[0]["username"] == "bob"
    assert resp.data[0]["is_following"] is True


# ==========================================================================
# CreativeFusionViewSet like / remix
# ==========================================================================
def _make_fusion(creator, **kw):
    defaults = dict(
        title_a="A",
        title_b="B",
        media_type_a="Anime",
        media_type_b="Manga",
        scenario_text="story",
    )
    defaults.update(kw)
    return CreativeFusion.objects.create(creator=creator, **defaults)


def test_fusion_like_toggle(auth_client, user, other_user):
    fusion = _make_fusion(other_user, is_public=True)
    url = reverse("api-fusions") + f"{fusion.id}/like/"
    r1 = auth_client.post(url)
    assert r1.status_code == 200
    assert r1.data["status"] == "liked"
    assert r1.data["likes_count"] == 1
    r2 = auth_client.post(url)
    assert r2.data["status"] == "unliked"
    assert r2.data["likes_count"] == 0


def test_fusion_remix(auth_client, user, other_user):
    parent = _make_fusion(other_user, is_public=True, chaos_level=10)
    url = reverse("api-fusions") + f"{parent.id}/remix/"
    resp = auth_client.post(url, {"chaos_level": 99}, format="json")
    assert resp.status_code == 201
    assert resp.data["chaos_level"] == 99
    assert resp.data["parent"] == parent.id


# ==========================================================================
# SocialViewSet dashboard / toggle_follow
# ==========================================================================
def test_social_dashboard(auth_client, user, other_user):
    Friendship.objects.create(from_user=user, to_user=other_user)
    Friendship.objects.create(from_user=other_user, to_user=user)
    resp = auth_client.get(reverse("api_social_dashboard"))
    assert resp.status_code == 200
    assert len(resp.data["following"]) == 1
    assert len(resp.data["followers"]) == 1


def test_social_dashboard_anonymous_returns_empty_network(api_client):
    """La page Communauté est publique : un visiteur anonyme charge le hub
    (cartes de navigation) avec un réseau vide, au lieu d'un 401 qui casse
    toute la page."""
    resp = api_client.get(reverse("api_social_dashboard"))
    assert resp.status_code == 200
    assert resp.data["following"] == []
    assert resp.data["followers"] == []


def test_social_toggle_follow_and_unfollow(auth_client, user, other_user):
    url = reverse("api_social_toggle_follow", args=[other_user.id])
    r1 = auth_client.post(url)
    assert r1.status_code == 200
    assert r1.data["status"] == "followed"
    assert Friendship.objects.filter(from_user=user, to_user=other_user).exists()
    r2 = auth_client.post(url)
    assert r2.data["status"] == "unfollowed"
    assert not Friendship.objects.filter(from_user=user, to_user=other_user).exists()


def test_social_toggle_follow_self(auth_client, user):
    url = reverse("api_social_toggle_follow", args=[user.id])
    resp = auth_client.post(url)
    assert resp.status_code == 400
    assert "yourself" in resp.data["error"]


def test_social_toggle_follow_missing_user(auth_client):
    url = reverse("api_social_toggle_follow", args=[999999])
    resp = auth_client.post(url)
    assert resp.status_code == 404


# ==========================================================================
# LeaderboardView
# ==========================================================================
def test_leaderboard_ranked(auth_client, user, other_user):
    user.profile.ranked_points = 500
    user.profile.save()
    other_user.profile.ranked_points = 100
    other_user.profile.save()
    resp = auth_client.get(reverse("api_leaderboard"))
    assert resp.status_code == 200
    assert resp.data[0]["username"] == "alice"
    assert resp.data[0]["is_me"] is True


def test_leaderboard_xp_mode(auth_client, user):
    user.profile.xp = 1234
    user.profile.save()
    resp = auth_client.get(reverse("api_leaderboard"), {"mode": "xp"})
    assert resp.status_code == 200
    assert resp.data[0]["points"] == 1234


# ==========================================================================
# ProfileDetailView
# ==========================================================================
def test_profile_detail_returns_achievements_and_fusions(other_user):
    """Regression: ``user.user_achievements`` (invalid reverse accessor) used to
    crash ProfileDetailView with a 500 for every existing user — fixed to
    ``userachievement_set``.
    """
    ach = Achievement.objects.create(code="A1", name="First", description="d", icon="x")
    UserAchievement.objects.create(user=other_user, achievement=ach)
    _make_fusion(other_user, is_public=True)
    client = APIClient()
    client.force_authenticate(user=other_user)
    resp = client.get(reverse("api_profile_detail", args=["bob"]))
    assert resp.status_code == 200
    assert resp.data["achievements_count"] == 1
    assert len(resp.data["recent_fusions"]) == 1


def test_profile_detail_exposes_level_progress(auth_client, user):
    """Le header du profil affiche le niveau, son titre et la progression vers
    le suivant : ces proprietes du modele doivent sortir dans le JSON."""
    user.profile.xp = 1250  # niveau 3, a mi-chemin du 4 (500 XP par niveau)
    user.profile.save()
    resp = auth_client.get(reverse("api_profile_detail", args=["alice"]))
    assert resp.status_code == 200
    assert resp.data["level"] == 3
    assert resp.data["level_title"] == user.profile.level_title
    assert resp.data["level_xp_progress"] == 50.0


PRIVATE_PROFILE_FIELDS = {
    "wallet_balance",
    "tier",
    "has_api_key",
    "personalization_settings",
    "last_win_date",
}


def test_profile_detail_is_public_shape_only(api_client, other_user):
    """Le profil public de bob ne doit livrer ni son e-mail, ni son solde, ni
    l'existence d'une cle API, ni ses reglages — a un anonyme comme a tout
    autre membre. Ces champs ne sortent que par /auth/me/ et /profiles/me/."""
    other_user.email = "bob@example.com"
    other_user.save()
    other_user.profile.wallet_balance = 1234
    other_user.profile.save()
    resp = api_client.get(reverse("api_profile_detail", args=["bob"]))
    assert resp.status_code == 200
    assert resp.data["username"] == "bob"
    assert "bob@example.com" not in str(resp.data)
    assert not PRIVATE_PROFILE_FIELDS & set(resp.data)
    # Ce que la page profil lit doit rester la.
    for key in (
        "xp",
        "level",
        "level_title",
        "level_xp_progress",
        "rank",
        "ranked_points",
        "total_wins",
        "total_games",
        "current_streak",
        "max_streak",
        "unlocked_badges",
        "custom_username_color",
        "avatar",
    ):
        assert key in resp.data, key


def test_profiles_collection_is_not_browsable(api_client, auth_client, other_user):
    """`/api/v1/profiles/` listait tous les profils (e-mail, solde...) a
    quiconque, et `/api/v1/profiles/<username>/` etait modifiable par tout
    membre connecte. Seules les actions (`me/`, `avatar/`...) ont une raison
    d'exister."""
    assert api_client.get("/api/v1/profiles/").status_code in (403, 404, 405)
    assert api_client.get("/api/v1/profiles/bob/").status_code in (403, 404, 405)
    before = other_user.profile.wallet_balance
    resp = auth_client.patch(
        "/api/v1/profiles/bob/", {"wallet_balance": 999999}, format="json"
    )
    assert resp.status_code in (403, 404, 405)
    other_user.profile.refresh_from_db()
    assert other_user.profile.wallet_balance == before


def test_profiles_me_still_serves_private_fields(auth_client, user):
    resp = auth_client.get("/api/v1/profiles/me/")
    assert resp.status_code == 200
    assert "wallet_balance" in resp.data


def test_profile_detail_not_found(auth_client):
    resp = auth_client.get(reverse("api_profile_detail", args=["ghost"]))
    assert resp.status_code == 404


# ==========================================================================
# MyCollectionView
# ==========================================================================
def test_my_collection(auth_client, user, other_user):
    _make_fusion(user)
    liked = _make_fusion(other_user, is_public=True)
    liked.likes.add(user)
    resp = auth_client.get(reverse("api_collection"))
    assert resp.status_code == 200
    assert len(resp.data["my_creations"]) == 1
    assert len(resp.data["my_likes"]) == 1


# ==========================================================================
# NotificationListView (GET marks read + POST)
# ==========================================================================
def test_notification_list_returns_latest_without_marking_read(auth_client, user):
    """Regression : ``.update()`` sur un queryset tranche (``[:50]``) levait
    TypeError -> 500 a chaque visite de la page. Le GET liste, il ne marque
    pas lu : la page surligne les non-lues et propose « tout marquer lu »."""
    Notification.objects.create(user=user, title="Hi", message="m", is_read=False)
    resp = auth_client.get(reverse("api_notifications"))
    assert resp.status_code == 200
    assert [n["title"] for n in resp.data] == ["Hi"]
    assert resp.data[0]["is_read"] is False
    assert Notification.objects.get(user=user).is_read is False


def test_notification_list_caps_at_fifty_most_recent(auth_client, user):
    for i in range(60):
        Notification.objects.create(user=user, title=f"n{i}", message="m")
    resp = auth_client.get(reverse("api_notifications"))
    assert resp.status_code == 200
    assert len(resp.data) == 50
    assert resp.data[0]["title"] == "n59"


def test_notification_list_only_own(auth_client, user, other_user):
    Notification.objects.create(user=other_user, title="theirs", message="m")
    resp = auth_client.get(reverse("api_notifications"))
    assert resp.status_code == 200
    assert resp.data == []


def test_notification_post_marks_all_read(auth_client, user, other_user):
    Notification.objects.create(user=user, title="a", message="m", is_read=False)
    Notification.objects.create(user=user, title="b", message="m", is_read=False)
    theirs = Notification.objects.create(
        user=other_user, title="c", message="m", is_read=False
    )
    resp = auth_client.post(reverse("api_notifications"), {}, format="json")
    assert resp.status_code == 200
    assert not Notification.objects.filter(user=user, is_read=False).exists()
    theirs.refresh_from_db()
    assert theirs.is_read is False


# ==========================================================================
# GameplaySessionListView
# ==========================================================================
def test_gameplay_history(auth_client, user):
    GameplaySession.objects.create(
        user=user,
        game_mode="classic",
        media_type="Anime",
        target_item="Naruto",
        history=[],
    )
    resp = auth_client.get(reverse("api_gameplay_history"), {"limit": 10})
    assert resp.status_code == 200
    assert len(resp.data) == 1
    assert resp.data[0]["target_item"] == "Naruto"


# ==========================================================================
# ClubEventViewSet create + join
# ==========================================================================
def test_club_event_create_officer(auth_client, user):
    club = DiscoveryClub.objects.create(name="EvClub", description="d", creator=user)
    ClubMembership.objects.create(user=user, club=club, role="Officer")
    resp = auth_client.post(
        reverse("api-club-events"),
        {
            "club": club.id,
            "title": "Movie Night",
            "description": "watch",
            "event_date": timezone.now().isoformat(),
        },
        format="json",
    )
    assert resp.status_code == 201
    assert ClubEvent.objects.filter(club=club, title="Movie Night").exists()


def test_club_event_create_non_officer_denied(auth_client, user):
    club = DiscoveryClub.objects.create(name="EvClub2", description="d", creator=user)
    ClubMembership.objects.create(user=user, club=club, role="Member")
    resp = auth_client.post(
        reverse("api-club-events"),
        {
            "club": club.id,
            "title": "Nope",
            "description": "x",
            "event_date": timezone.now().isoformat(),
        },
        format="json",
    )
    assert resp.status_code == 403


def test_club_event_create_not_member_denied(auth_client, user, other_user):
    club = DiscoveryClub.objects.create(
        name="EvClub3", description="d", creator=other_user
    )
    resp = auth_client.post(
        reverse("api-club-events"),
        {
            "club": club.id,
            "title": "Nope",
            "description": "x",
            "event_date": timezone.now().isoformat(),
        },
        format="json",
    )
    assert resp.status_code == 403


# ClubEventViewSet ``join`` action has no URL route; dispatch it directly.
def _dispatch_event_join(user, event_id):
    from animetix.api.social import ClubEventViewSet
    from rest_framework.test import APIRequestFactory, force_authenticate

    factory = APIRequestFactory()
    request = factory.post("/", {}, format="json")
    force_authenticate(request, user=user)
    view = ClubEventViewSet.as_view({"post": "join"})
    return view(request, pk=event_id)


def test_club_event_join_toggle(user):
    club = DiscoveryClub.objects.create(name="EvClub4", description="d", creator=user)
    ClubMembership.objects.create(user=user, club=club, role="Member")
    event = ClubEvent.objects.create(
        club=club, title="Party", description="d", event_date=timezone.now()
    )
    r1 = _dispatch_event_join(user, event.id)
    assert r1.status_code == 200
    assert r1.data["status"] == "joined"
    r2 = _dispatch_event_join(user, event.id)
    assert r2.data["status"] == "left"


def test_club_event_join_not_member(user, other_user):
    club = DiscoveryClub.objects.create(
        name="EvClub5", description="d", creator=other_user
    )
    event = ClubEvent.objects.create(
        club=club, title="Party", description="d", event_date=timezone.now()
    )
    resp = _dispatch_event_join(user, event.id)
    assert resp.status_code == 403


# ==========================================================================
# L'action `join` d'un evenement de club EXISTAIT sans etre ROUTEE
# ==========================================================================
#
# Mesure du 2026-09-10 : `socialService.joinEvent` appelle
# `/api/v1/club-events/<id>/join/`, et cette URL ne resolvait vers AUCUNE route.
#
# La cause n'etait pas une faute de frappe cote client. `ClubEventViewSet.join`
# existe depuis toujours -- `@action(detail=True, methods=["post"])`, avec sa
# verification d'appartenance au club et son bascule join/leave -- mais
# `social_urls.py` declare ses chemins un par un avec `as_view({...})`, ce qui
# n'enregistre PAS les `@action` qu'un routeur DRF aurait exposees. Le code
# etait ecrit, relu, garde par permission... et injoignable.
#
# Ces tests asservissent la ROUTE autant que l'action : sans l'enregistrement,
# `reverse("api-club-event-join")` leve `NoReverseMatch` et ils rougissent.


def _evenement(club):
    from django.utils import timezone  # noqa: E402

    return ClubEvent.objects.create(
        club=club,
        title="Marathon Ghibli",
        description="Nuit entiere.",
        event_date=timezone.now(),
    )


def test_club_event_join_route_is_reachable_for_a_member(auth_client, user):
    club = DiscoveryClub.objects.create(
        name="Cinephiles", description="x", creator=user, is_private=False
    )
    ClubMembership.objects.create(user=user, club=club, role="Member")
    event = _evenement(club)

    resp = auth_client.post(reverse("api-club-event-join", args=[event.id]))

    assert resp.status_code == 200
    assert resp.data["status"] == "joined"
    assert resp.data["participants_count"] == 1
    assert user in event.participants.all()


def test_club_event_join_toggles_off_on_a_second_call(auth_client, user):
    """L'action est un BASCULE : le second appel retire le participant. Sans ce
    test, une implementation qui ne ferait qu'ajouter satisferait le premier."""
    club = DiscoveryClub.objects.create(
        name="Cinephiles", description="x", creator=user, is_private=False
    )
    ClubMembership.objects.create(user=user, club=club, role="Member")
    event = _evenement(club)
    url = reverse("api-club-event-join", args=[event.id])

    auth_client.post(url)
    resp = auth_client.post(url)

    assert resp.data["status"] == "left"
    assert resp.data["participants_count"] == 0


def test_club_event_join_refuses_a_non_member(auth_client, user, other_user):
    """La garde d'appartenance : elle etait ecrite et n'avait jamais pu tourner,
    faute de route."""
    club = DiscoveryClub.objects.create(
        name="Prive", description="x", creator=other_user, is_private=False
    )
    ClubMembership.objects.create(user=other_user, club=club, role="Officer")
    event = _evenement(club)

    resp = auth_client.post(reverse("api-club-event-join", args=[event.id]))

    assert resp.status_code == 403
    assert user not in event.participants.all()
