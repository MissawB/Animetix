"""La page Berrix lit ses nombres sur l'API, jamais recopiés : l'endpoint est
public, renvoie la table des prix et les constantes de gain telles que le
backend les applique. Et `/sponsors/` — Boost sans effet, dons vers un Patreon
inexistant, badge donné sans vérification — répond 410, pas la coquille SPA."""

import pytest
from core.domain.services.berrix_economy import (
    DAILY_GRANT_BX,
    DAILY_GRANT_COOLDOWN_HOURS,
    FEATURE_BX_COSTS,
    MINING_REWARD_BX,
)
from django.urls import reverse


@pytest.mark.django_db
def test_les_prix_sont_publics_et_sont_ceux_du_backend(api_client):
    response = api_client.get(reverse("api_wallet_costs"))

    assert response.status_code == 200
    assert response.data["feature_costs"] == FEATURE_BX_COSTS
    assert response.data["daily_grant_bx"] == DAILY_GRANT_BX
    assert response.data["daily_grant_cooldown_hours"] == DAILY_GRANT_COOLDOWN_HOURS
    assert response.data["mining_reward_bx"] == MINING_REWARD_BX
    assert response.data["mining_cooldown_seconds"] == 180
    # Les jeux à IA y sont : c'est ce que la page affiche en premier.
    for key in ("vision_clip", "paradox", "vs_battle"):
        assert key in response.data["feature_costs"]


@pytest.mark.django_db
def test_sponsors_repond_410_et_non_la_coquille_spa(client):
    response = client.get("/fr/sponsors/")
    assert response.status_code == 410


def test_hub_et_amis_repondent_410_depuis_la_fusion_dans_ensemble(client):
    """`/social/hub/` et `/social/friends/` affichaient les mêmes abonnements
    que `/social/dashboard/` ; la page « Ensemble » les a absorbés."""
    for route in ("/fr/social/hub/", "/en/social/friends/"):
        assert client.get(route).status_code == 410, route
