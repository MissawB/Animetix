"""Endpoint d'état du service Suwayomi.

Le lecteur en a besoin : les pages arrivent par des balises <img> vers le
proxy, et une <img> ne peut pas lire un corps JSON. Sans cet endpoint, le
lecteur ne peut pas distinguer « ça démarre » de « c'est cassé ».
"""

import pytest
from animetix.containers import Container
from core.ports.compute_lifecycle_port import ComputeLifecyclePort, WakeState
from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework.test import APIClient


class SpyLifecycle(ComputeLifecyclePort):
    def __init__(self, state=WakeState.ASLEEP):
        self.state = state
        self.ensure_awake_calls = 0

    def peek(self):
        return self.state

    def ensure_awake(self):
        self.ensure_awake_calls += 1
        return WakeState.STARTING


# `reset_last_overriding()` et NON `reset_override()` : ce dernier vide toute
# la pile de surcharges et detache les liaisons de sous-conteneur, ce qui casse
# les tests SUIVANTS de facon dependante de l'ordre — et seulement en CI.
# Garde : `tests/test_di_hygiene.py`.
@pytest.fixture
def lifecycle():
    spy = SpyLifecycle()
    Container.persistence.suwayomi_lifecycle.override(spy)
    yield spy
    Container.persistence.suwayomi_lifecycle.reset_last_overriding()
    Container.persistence.suwayomi_lifecycle.reset()


@pytest.fixture
def auth_client(db):
    user = get_user_model().objects.create_user(username="lecteur", password="x")
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.mark.django_db
def test_get_rend_l_etat_sans_rien_demarrer(lifecycle):
    """Consulter l'état est public ET sans effet de bord. Si un GET réveillait
    la machine, n'importe quel robot d'indexation la rallumerait en boucle."""
    res = APIClient().get(reverse("api_suwayomi_status"))

    assert res.status_code == 200
    assert res.json()["state"] == "asleep"
    assert lifecycle.ensure_awake_calls == 0


@pytest.mark.django_db
def test_get_rend_running_quand_la_machine_tourne(lifecycle):
    lifecycle.state = WakeState.RUNNING

    res = APIClient().get(reverse("api_suwayomi_status"))

    assert res.json()["state"] == "running"


@pytest.mark.django_db
def test_post_reveille_pour_un_compte_connecte(lifecycle, auth_client):
    res = auth_client.post(reverse("api_suwayomi_status"))

    assert res.status_code == 200
    assert res.json()["state"] == "starting"
    assert lifecycle.ensure_awake_calls == 1


@pytest.mark.django_db
def test_post_est_refuse_a_un_anonyme(lifecycle):
    """C'est le bouton « réveiller » : le laisser public rendrait inutile la
    restriction posée sur le chemin d'erreur."""
    res = APIClient().post(reverse("api_suwayomi_status"))

    assert res.status_code in (401, 403)
    assert lifecycle.ensure_awake_calls == 0


@pytest.mark.django_db
def test_retry_after_est_expose_dans_le_corps(lifecycle):
    """Le front lit `retry_after` du corps pour cadencer sa reprise ; le mettre
    seulement en en-tête obligerait à lire les en-têtes d'un 200."""
    res = APIClient().get(reverse("api_suwayomi_status"))

    assert res.json()["retry_after"] == 15
