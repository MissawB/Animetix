"""Les endpoints qui CREDITENT des Bx ont leur propre plafond.

Les throttles DRF par defaut (`user 1000/day`, `user_burst 120/min`) sont
partages entre TOUTES les vues et n'ont jamais ete concus comme une limite
economique : ils autorisaient 120 credits par minute sur un endpoint createur
de monnaie. Un scope dedie rend la limite explicite et independante du reste.

Ce throttle est une defense en profondeur, pas la protection principale : le
cooldown de `refill_quota` vit en base (une transaction), donc un vidage de
cache ne le rouvre pas. Le throttle, lui, vit dans le cache.
"""

import pytest
from animetix.api.throttles import BxCreditThrottle
from django.contrib.auth.models import User
from django.core.cache import cache
from rest_framework import status
from rest_framework.test import APIClient

URL_WATCH_AD = "/api/v1/billing/wallet/watch-ad/"


@pytest.fixture(autouse=True)
def _etat_propre(monkeypatch, settings):
    """Cache vide : l'etat de throttle survit sinon d'un test a l'autre."""
    cache.clear()
    monkeypatch.delenv("REWARDED_ADS_PROVIDER", raising=False)
    settings.DEBUG = True  # mode stub autorise, sinon la vue rend 402
    yield
    cache.clear()


@pytest.mark.django_db
def test_le_scope_bx_credit_existe_et_est_configure(settings):
    assert "bx_credit" in settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]


@pytest.mark.django_db
def test_les_credits_repetes_finissent_par_etre_refuses(monkeypatch):
    """Un plafond dedie, atteint bien avant les 120/min des defauts DRF.

    Le debit est abaisse en patchant `THROTTLE_RATES` sur la CLASSE, et non par
    `override_settings` : `SimpleRateThrottle.THROTTLE_RATES` est un attribut de
    classe lie a `api_settings.DEFAULT_THROTTLE_RATES` A L'IMPORT. Surcharger le
    reglage Django ne l'atteint donc jamais, et un test ecrit ainsi passerait
    quel que soit le debit configure — vacuous. Verifie : sous
    `override_settings`, `BxCreditThrottle().rate` vaut toujours 10/hour.
    """
    monkeypatch.setattr(
        BxCreditThrottle,
        "THROTTLE_RATES",
        {**BxCreditThrottle.THROTTLE_RATES, "bx_credit": "3/hour"},
    )
    assert BxCreditThrottle().rate == "3/hour"

    user = User.objects.create_user(username="credit_en_rafale", password="pw")
    client = APIClient()
    client.force_authenticate(user=user)

    codes = [client.post(URL_WATCH_AD).status_code for _ in range(4)]

    assert codes[:3] == [status.HTTP_200_OK] * 3
    assert codes[3] == status.HTTP_429_TOO_MANY_REQUESTS
