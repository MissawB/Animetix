"""Les Berrix de l'exploration du graphe : rien de rendu, rien de débité.

`GraphNeighborsView` débitait 10 Bx **avant** d'interroger le graphe. Or
l'adaptateur Neo4j avale toute exception et rend ``{"nodes": [], "links": []}``
-- et l'instance Neo4j de prod n'existe plus (DNS « Non-existent domain »). Un
utilisateur payait donc 10 Bx pour un 200 vide, à chaque clic, sans trace.

Trois chemins, mesurés sur le SOLDE et non sur un `deduct_berrix` patché :
un voisinage vide ne coûte rien ; un voisinage rendu coûte le tarif ; un solde
insuffisant est refusé (402) sans même interroger le graphe.
"""

from unittest.mock import MagicMock

import pytest
from animetix.containers import get_container
from animetix.models import Profile
from core.domain.services.berrix_economy import FEATURE_BX_COSTS
from django.contrib.auth.models import User
from rest_framework.test import APIClient

URL = "/api/v1/graph/neighbors/?id=42&type=anime&depth=1"


@pytest.fixture
def explorer(db):
    client = APIClient()
    user = User.objects.create_user(username="explorer", password="pw")
    Profile.objects.filter(user=user).update(wallet_balance=100)
    client.force_authenticate(user=user)
    return client, user


@pytest.fixture
def graph():
    mock = MagicMock()
    container = get_container()
    container.persistence.graph_persistence_port.override(mock)
    yield mock
    container.persistence.graph_persistence_port.reset_last_overriding()


def _solde(user):
    return Profile.objects.get(user=user).wallet_balance


@pytest.mark.django_db
def test_an_empty_neighbourhood_costs_nothing(explorer, graph):
    """LE cas de prod : le graphe est absent, l'adaptateur rend vide."""
    client, user = explorer
    graph.get_neighborhood.return_value = {"nodes": [], "links": []}

    response = client.get(URL)

    assert response.status_code == 200
    assert response.data == {"nodes": [], "links": []}
    assert _solde(user) == 100


@pytest.mark.django_db
def test_a_rendered_neighbourhood_costs_the_tariff(explorer, graph):
    client, user = explorer
    graph.get_neighborhood.return_value = {
        "nodes": [{"id": 1, "labels": ["Media"], "properties": {}}],
        "links": [],
    }

    response = client.get(URL)

    assert response.status_code == 200
    assert _solde(user) == 100 - FEATURE_BX_COSTS["knowledge_graph"]


@pytest.mark.django_db
def test_an_empty_wallet_is_refused_before_any_query(explorer, graph):
    client, user = explorer
    Profile.objects.filter(user=user).update(wallet_balance=0)

    response = client.get(URL)

    assert response.status_code == 402
    graph.get_neighborhood.assert_not_called()
    assert _solde(user) == 0
