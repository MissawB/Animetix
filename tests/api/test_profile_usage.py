"""`GET /api/v1/profiles/usage/` : ce que la page « Consommation IA » lit.

La page `/auth/usage/` et le type `AIUsageData` existaient depuis juin ; la
route, jamais. Tant que `ProfileViewSet` avait une route de détail,
`profiles/usage/` résolvait dessus (« usage » pris pour un identifiant) et la
garde d'URL était verte à tort ; `987dbe84` a fermé le détail et la garde a
rougi. Ici la vue existe enfin, et sa forme est celle du type front, mesurée
sur des lignes `AITokenUsage` réelles — pas sur un port mocké.
"""

import datetime as dt

import pytest
from animetix.models import AITokenUsage
from django.contrib.auth.models import User
from django.urls import resolve, reverse
from django.utils import timezone
from rest_framework.test import APIClient

pytestmark = pytest.mark.django_db


@pytest.fixture
def membre():
    user = User.objects.create_user(username="lecteur", password="pw")
    # Par l'instance, pas par `update()` : le signal de création laisse
    # `user.profile` en cache, et c'est cette instance que la vue lira.
    user.profile.tier = "premium"
    user.profile.save()
    client = APIClient()
    client.force_authenticate(user)
    return client, user


def _ligne(user, tokens, cost, days_ago=0):
    row = AITokenUsage.objects.create(
        user=user,
        engine="test",
        input_tokens=tokens // 2,
        output_tokens=tokens - tokens // 2,
        total_tokens=tokens,
        cost_estimate=cost,
    )
    if days_ago:
        AITokenUsage.objects.filter(pk=row.pk).update(
            created_at=timezone.now() - dt.timedelta(days=days_ago)
        )
    return row


def test_the_route_the_page_calls_resolves():
    match = resolve("/api/v1/profiles/usage/")
    assert match.url_name == "profiles-usage"


def test_an_anonymous_visitor_is_refused():
    # 403 et non 401 : aucune classe d'auth du dépôt ne pose de challenge
    # `WWW-Authenticate`, DRF rend alors Forbidden — même valeur que partout.
    assert APIClient().get(reverse("profiles-usage")).status_code == 403


def test_the_response_has_the_shape_the_page_reads(membre):
    client, user = membre
    _ligne(user, 1000, 0.01)
    _ligne(user, 3000, 0.02)
    _ligne(user, 500, 0.005, days_ago=1)
    autre = User.objects.create_user(username="autre", password="pw")
    _ligne(autre, 99999, 9.0)  # un autre membre : invisible ici

    data = client.get(reverse("profiles-usage")).json()

    assert data["tier"] == "premium"
    assert data["limits"] == {"daily_tokens": 1_000_000, "daily_requests": 500}
    assert data["usage_today"] == {
        "tokens": 4000,
        "requests": 2,
        "estimated_cost_usd": 0.03,
        "tokens_percent": 0.4,
        "requests_percent": 0.4,
    }
    assert len(data["history"]) == 7
    assert data["history"][-1]["date"] == timezone.now().date().isoformat()
    assert data["history"][-1] == {
        "date": timezone.now().date().isoformat(),
        "tokens": 4000,
        "requests": 2,
    }
    assert data["history"][-2]["tokens"] == 500
    assert all(point["tokens"] == 0 for point in data["history"][:-2])


def test_percentages_are_capped_at_one_hundred(membre):
    client, user = membre
    user.profile.tier = "free"  # 50 000 tokens / jour
    user.profile.save()
    _ligne(user, 80_000, 1.0)

    data = client.get(reverse("profiles-usage")).json()

    assert data["usage_today"]["tokens_percent"] == 100
    assert data["usage_today"]["requests_percent"] == 3.33  # arrondi au centième
