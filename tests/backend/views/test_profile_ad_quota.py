from datetime import timedelta

import pytest
from animetix.models import AITokenUsage, WalletTransaction
from django.contrib.auth.models import User
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

URL_REFILL = "/api/v1/profiles/refill_quota/"


@pytest.mark.django_db
def test_refill_quota_endpoint():
    user = User.objects.create_user(username="testaduser", password="password123")
    client = APIClient()
    client.force_authenticate(user=user)

    # Créer un usage pour aujourd'hui
    AITokenUsage.objects.create(
        user=user,
        engine="gpt-4o",
        input_tokens=1000,
        output_tokens=2000,
        total_tokens=3000,
        cost_estimate=0.05,
    )

    # Vérifier que l'usage existe
    assert AITokenUsage.objects.filter(user=user).count() == 1

    # Appeler refill_quota
    url = "/api/v1/profiles/refill_quota/"
    response = client.post(url)

    assert response.status_code == status.HTTP_200_OK
    assert response.data["status"] == "refilled"
    assert response.data["deleted_records"] == 1

    # Vérifier que l'usage a été supprimé
    assert AITokenUsage.objects.filter(user=user).count() == 0


def _client_authentifie(nom):
    user = User.objects.create_user(username=nom, password="password123")
    client = APIClient()
    client.force_authenticate(user=user)
    return user, client


@pytest.mark.django_db
def test_un_second_appel_dans_les_24h_est_refuse_et_ne_credite_rien():
    """Le type de transaction s'appelle `daily_grant` : il doit l'etre vraiment.

    Sans cooldown, chaque POST credite 1000 Bx et rien dans la vue ne lit la
    date du dernier credit.
    """
    user, client = _client_authentifie("refill_deux_fois")

    assert client.post(URL_REFILL).status_code == status.HTTP_200_OK
    user.profile.refresh_from_db()
    solde_apres_le_premier = user.profile.wallet_balance

    seconde = client.post(URL_REFILL)

    assert seconde.status_code == status.HTTP_429_TOO_MANY_REQUESTS
    user.profile.refresh_from_db()
    assert user.profile.wallet_balance == solde_apres_le_premier
    assert (
        WalletTransaction.objects.filter(
            user=user, transaction_type="daily_grant"
        ).count()
        == 1
    )


@pytest.mark.django_db
def test_le_credit_redevient_possible_apres_24h():
    user, client = _client_authentifie("refill_apres_delai")

    assert client.post(URL_REFILL).status_code == status.HTTP_200_OK
    # `created_at` est auto_now_add : on ne peut le reculer qu'en UPDATE.
    WalletTransaction.objects.filter(user=user).update(
        created_at=timezone.now() - timedelta(hours=25)
    )

    seconde = client.post(URL_REFILL)

    assert seconde.status_code == status.HTTP_200_OK
    assert (
        WalletTransaction.objects.filter(
            user=user, transaction_type="daily_grant"
        ).count()
        == 2
    )


@pytest.mark.django_db
def test_le_refus_dit_quand_le_prochain_credit_sera_possible():
    user, client = _client_authentifie("refill_prochain")
    client.post(URL_REFILL)

    seconde = client.post(URL_REFILL)

    assert "prochain_credit" in seconde.data
