import pytest
from animetix.models import ClubMembership, DiscoveryClub
from django.contrib.auth.models import User
from django.urls import reverse
from rest_framework import status


@pytest.fixture
def premium_user(db):
    user = User.objects.create_user(username="premium_user", password="password")
    user.profile.tier = "premium"
    user.profile.save()
    return user


@pytest.fixture
def free_user(db):
    user = User.objects.create_user(username="free_user", password="password")
    user.profile.tier = "free"
    user.profile.save()
    return user


@pytest.mark.django_db
class TestClubsCRUD:
    def test_create_club_premium_success(self, api_client, premium_user):
        api_client.force_authenticate(user=premium_user)
        url = reverse("api-clubs")
        data = {
            "name": "Premium Club",
            "description": "A club for premium members",
            "theme": "Anime",
        }
        response = api_client.post(url, data, format="json")
        assert response.status_code == status.HTTP_201_CREATED
        assert DiscoveryClub.objects.filter(name="Premium Club").exists()
        # Verify founder is officer
        club = DiscoveryClub.objects.get(name="Premium Club")
        assert ClubMembership.objects.filter(
            user=premium_user, club=club, role="Officer"
        ).exists()

    def test_any_member_can_found_a_club(self, api_client, free_user):
        """Premium n'existe plus sur le site : la création était refusée à tous."""
        api_client.force_authenticate(user=free_user)
        response = api_client.post(
            reverse("api-clubs"),
            {"name": "Free Club", "description": "d", "theme": "Anime"},
            format="json",
        )
        assert response.status_code == status.HTTP_201_CREATED
        club = DiscoveryClub.objects.get(name="Free Club")
        assert ClubMembership.objects.filter(
            user=free_user, club=club, role="Officer"
        ).exists()

    def _clubs(self, owner, n):
        return [
            DiscoveryClub.objects.create(
                name=f"Club {i}", description="d", theme="T", creator=owner
            )
            for i in range(n)
        ]

    def test_three_joins_per_week(self, api_client, free_user, premium_user):
        clubs = self._clubs(premium_user, 4)
        api_client.force_authenticate(user=free_user)
        for club in clubs[:3]:
            url = reverse("api-club-join", kwargs={"pk": club.id})
            assert api_client.post(url).status_code == status.HTTP_200_OK
        response = api_client.post(reverse("api-club-join", kwargs={"pk": clubs[3].id}))
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert response.data["code"] == "weekly_join_limit"
        assert "cette semaine" in response.data["error"]

    def test_the_limit_resets_after_seven_days(
        self, api_client, free_user, premium_user
    ):
        from datetime import timedelta

        from django.utils import timezone

        clubs = self._clubs(premium_user, 4)
        for club in clubs[:3]:
            ClubMembership.objects.create(user=free_user, club=club)
        ClubMembership.objects.filter(user=free_user).update(
            joined_at=timezone.now() - timedelta(days=8)
        )
        api_client.force_authenticate(user=free_user)
        response = api_client.post(reverse("api-club-join", kwargs={"pk": clubs[3].id}))
        assert response.status_code == status.HTTP_200_OK

    def test_founded_clubs_do_not_count(self, api_client, free_user, premium_user):
        for club in self._clubs(free_user, 3):
            ClubMembership.objects.create(user=free_user, club=club, role="Officer")
        other = DiscoveryClub.objects.create(
            name="Other", description="d", theme="T", creator=premium_user
        )
        api_client.force_authenticate(user=free_user)
        response = api_client.post(reverse("api-club-join", kwargs={"pk": other.id}))
        assert response.status_code == status.HTTP_200_OK

    def test_leave_club(self, api_client, free_user, premium_user):
        club = DiscoveryClub.objects.create(
            name="Leave Club",
            description="Testing leave",
            theme="Theme",
            creator=premium_user,
        )
        ClubMembership.objects.create(user=free_user, club=club)

        api_client.force_authenticate(user=free_user)
        url = reverse("api-club-leave", kwargs={"pk": club.id})
        response = api_client.post(url)
        assert response.status_code == status.HTTP_200_OK
        assert not ClubMembership.objects.filter(user=free_user, club=club).exists()
