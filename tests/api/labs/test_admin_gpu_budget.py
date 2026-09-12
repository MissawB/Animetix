"""Lire le journal du bail VRAM : réservé aux admins, rend résidents et journal.

Le moteur injecté est une chaîne `FallbackInferenceAdapter` dont `.adapters`
porte les adaptateurs concrets ; seul `UnifiedInferenceAdapter` a un vrai
`gpu_budget`. La vue prend le PREMIER adaptateur qui en expose un, et rend des
listes vides quand aucun n'en a (prod : `[brain_api, google_genai]`).
"""

from types import SimpleNamespace

import pytest
from animetix.containers import get_container
from django.contrib.auth.models import User
from django.urls import reverse
from rest_framework.test import APIClient

JOURNAL = [
    {"t": 1_757_700_000.0, "event": "load", "capability": "llm", "free_mb": 1200},
    {"t": 1_757_700_012.5, "event": "evict", "capability": "llm", "free_mb": 6900},
    {"t": 1_757_700_013.0, "event": "load", "capability": "flux", "free_mb": 300},
]


class FakeBudget:
    def __init__(self, residents, journal):
        self._residents, self.journal = residents, journal

    def residents(self):
        return list(self._residents)


def _override(engine):
    container = get_container()
    container.inference.inference_engine.override(engine)
    return container


@pytest.fixture
def chain_with_budget():
    engine = SimpleNamespace(
        adapters=[
            SimpleNamespace(),  # un adaptateur sans bail, en tête : on le saute
            SimpleNamespace(gpu_budget=FakeBudget(["flux"], JOURNAL)),
            SimpleNamespace(gpu_budget=FakeBudget(["ne-doit-pas-gagner"], [])),
        ]
    )
    container = _override(engine)
    yield engine
    container.inference.inference_engine.reset_last_overriding()


@pytest.fixture
def chain_without_budget():
    engine = SimpleNamespace(adapters=[SimpleNamespace(), SimpleNamespace()])
    container = _override(engine)
    yield engine
    container.inference.inference_engine.reset_last_overriding()


def _admin():
    client = APIClient()
    client.force_authenticate(User.objects.create_superuser("root", "r@x", "pw"))
    return client


@pytest.mark.django_db
def test_a_regular_user_is_refused(chain_with_budget):
    client = APIClient()
    client.force_authenticate(User.objects.create_user("u", password="pw"))
    assert client.get(reverse("api_labs_admin_gpu_budget")).status_code == 403


@pytest.mark.django_db
def test_an_admin_reads_residents_and_journal_of_the_first_budget(chain_with_budget):
    response = _admin().get(reverse("api_labs_admin_gpu_budget"))
    assert response.status_code == 200
    assert response.data["residents"] == ["flux"]
    assert response.data["journal"] == JOURNAL
    assert "vram_free_mb" in response.data


@pytest.mark.django_db
def test_a_chain_without_any_budget_renders_empty_lists(chain_without_budget):
    response = _admin().get(reverse("api_labs_admin_gpu_budget"))
    assert response.status_code == 200
    assert response.data["residents"] == []
    assert response.data["journal"] == []
    assert "vram_free_mb" in response.data


@pytest.mark.django_db
def test_an_engine_that_is_not_a_chain_exposes_its_own_budget():
    """Sans `FallbackInferenceAdapter` (override direct d'un adaptateur), le
    moteur lui-même porte le bail."""
    engine = SimpleNamespace(gpu_budget=FakeBudget(["llm"], JOURNAL[:1]))
    container = _override(engine)
    try:
        response = _admin().get(reverse("api_labs_admin_gpu_budget"))
    finally:
        container.inference.inference_engine.reset_last_overriding()
    assert response.status_code == 200
    assert response.data["residents"] == ["llm"]
    assert response.data["journal"] == JOURNAL[:1]
