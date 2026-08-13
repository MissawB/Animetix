"""La vue de recharge ne doit pas crediter en mode stub hors developpement.

Le mode stub est l'etat NORMAL de la production : `REWARDED_ADS_PROVIDER` n'y
est volontairement pas pose tant qu'AdSense n'est pas valide. Sans ce garde,
chaque POST creditait `ad_reward_bx()` Bx sans aucune preuve de visionnage.
"""

import pytest
from animetix.models import WalletTransaction
from django.contrib.auth.models import User
from rest_framework import status
from rest_framework.test import APIClient

URL_WATCH_AD = "/api/v1/billing/wallet/watch-ad/"


@pytest.fixture(autouse=True)
def _mode_stub(monkeypatch):
    monkeypatch.delenv("REWARDED_ADS_PROVIDER", raising=False)


def _client_authentifie(nom):
    user = User.objects.create_user(username=nom, password="password123")
    client = APIClient()
    client.force_authenticate(user=user)
    return user, client


@pytest.mark.django_db
def test_hors_developpement_le_stub_ne_credite_rien(settings):
    settings.DEBUG = False
    user, client = _client_authentifie("stub_en_prod")
    solde_initial = user.profile.wallet_balance

    reponse = client.post(URL_WATCH_AD)

    assert reponse.status_code == status.HTTP_402_PAYMENT_REQUIRED
    user.profile.refresh_from_db()
    assert user.profile.wallet_balance == solde_initial
    assert not WalletTransaction.objects.filter(user=user).exists()


@pytest.mark.django_db
def test_en_developpement_le_stub_credite_toujours(settings):
    settings.DEBUG = True
    user, client = _client_authentifie("stub_en_dev")
    solde_initial = user.profile.wallet_balance

    reponse = client.post(URL_WATCH_AD)

    assert reponse.status_code == status.HTTP_200_OK
    user.profile.refresh_from_db()
    assert user.profile.wallet_balance > solde_initial
