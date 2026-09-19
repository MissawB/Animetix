"""Les trois labs qui enchaînent des appels au 27B, après la sonde du 2026-09-18.

- Débat : la page envoie `media_title`, le service attend `target_media` ;
  `**validated_data` faisait 500 sur CHAQUE débat en prod sans qu'un test le
  voie (service mocké). Ici le mock est autospecifié : la signature compte.
- ToT et contrefactuel : les services avalaient toute panne du moteur et
  rendaient un texte de remplacement en 200, facturé. Le budget de temps et
  les pannes typées remontent maintenant jusqu'à un 503 sans débit.
"""

from unittest.mock import MagicMock, create_autospec

import pytest
from animetix.containers import get_container
from animetix.models import Profile
from core.domain.entities.exceptions import (
    EngineWarmingUpError,
    RequestBudgetExceededError,
)
from core.domain.services.berrix_economy import FEATURE_BX_COSTS
from core.domain.services.counterfactual_simulator import (
    CounterfactualConversationSimulator,
)
from core.domain.services.self_play_debate_service import SelfPlayDebateService
from core.domain.services.tree_of_thoughts_service import TreeOfThoughtsSearchService
from django.urls import reverse
from rest_framework.test import APIClient

SOLDE = 1_000


@pytest.fixture
def client(django_user_model):
    user = django_user_model.objects.create_user("chaineur", password="x")
    Profile.objects.update_or_create(user=user, defaults={"wallet_balance": SOLDE})
    c = APIClient()
    c.force_authenticate(user=user)
    return c, user


def _solde(user):
    return Profile.objects.get(user=user).wallet_balance


def _override(provider, value):
    provider.override(value)
    return provider


# --- débat -------------------------------------------------------------------


@pytest.mark.django_db
def test_the_debate_view_calls_the_real_service_signature(client):
    c, user = client
    service = create_autospec(SelfPlayDebateService, instance=True)
    service.run_debate.return_value = {"pro_argument": "p", "anti_argument": "a"}
    provider = _override(get_container().core.self_play_debate_service, service)
    try:
        r = c.post(
            reverse("api_debate_arena"),
            {"media_title": "Death Note", "topic": "Light est-il un héros ?"},
            format="json",
        )
    finally:
        provider.reset_last_overriding()

    assert r.status_code == 200, r.data
    service.run_debate.assert_called_once_with(
        target_media="Death Note", topic="Light est-il un héros ?"
    )
    assert _solde(user) == SOLDE - FEATURE_BX_COSTS["ai_debate"]


@pytest.mark.django_db
def test_a_debate_over_budget_says_so_and_charges_nothing(client):
    c, user = client
    service = create_autospec(SelfPlayDebateService, instance=True)
    service.run_debate.side_effect = RequestBudgetExceededError("generate")
    provider = _override(get_container().core.self_play_debate_service, service)
    try:
        r = c.post(
            reverse("api_debate_arena"),
            {"media_title": "Death Note", "topic": "?"},
            format="json",
        )
    finally:
        provider.reset_last_overriding()

    assert r.status_code == 503
    assert r.data["error"] == "budget_exceeded"
    assert "débité" in r.data["message"]
    assert _solde(user) == SOLDE


# --- Tree-of-Thoughts : le VRAI service, un moteur qui tombe --------------


@pytest.mark.django_db
def test_tot_no_longer_fabricates_thoughts_when_the_engine_is_loading(client):
    c, user = client
    engine = MagicMock()
    engine.generate.side_effect = EngineWarmingUpError("llm : attente du GPU")
    service = TreeOfThoughtsSearchService(
        inference_engine=engine, prompt_manager=MagicMock()
    )
    provider = _override(get_container().core.tree_of_thoughts_service, service)
    try:
        r = c.post(reverse("api_tot_lab"), {"query": "Pourquoi ?"}, format="json")
    finally:
        provider.reset_last_overriding()

    assert r.status_code == 503, r.data
    assert r.data["error"] == "warming_up"
    assert _solde(user) == SOLDE  # avant : 200 « Thought option 1 » et débit


@pytest.mark.django_db
def test_tot_over_budget_is_a_typed_503_without_charge(client):
    c, user = client
    engine = MagicMock()
    engine.generate.side_effect = RequestBudgetExceededError("generate")
    service = TreeOfThoughtsSearchService(
        inference_engine=engine, prompt_manager=MagicMock()
    )
    provider = _override(get_container().core.tree_of_thoughts_service, service)
    try:
        r = c.post(reverse("api_tot_lab"), {"query": "Pourquoi ?"}, format="json")
    finally:
        provider.reset_last_overriding()

    assert r.status_code == 503
    assert r.data["error"] == "budget_exceeded"
    assert _solde(user) == SOLDE


# --- contrefactuel : le VRAI service, débit APRÈS ----------------------------


@pytest.mark.django_db
def test_counterfactual_charges_after_the_work_not_before(client):
    c, user = client
    engine = MagicMock()
    engine.generate.side_effect = EngineWarmingUpError("llm : attente du GPU")
    service = CounterfactualConversationSimulator(inference_engine=engine)
    provider = _override(get_container().core.counterfactual_simulator, service)
    try:
        r = c.post(
            reverse("api_counterfactual"),
            {"what_if": "Et si ?", "actual_context": []},
            format="json",
        )
    finally:
        provider.reset_last_overriding()

    assert r.status_code == 503, r.data
    assert r.data["error"] == "warming_up"
    assert _solde(user) == SOLDE  # avant : 10 Bx partis puis « Réponse simulée »


@pytest.mark.django_db
def test_counterfactual_still_charges_a_real_answer(client):
    c, user = client
    engine = MagicMock()
    engine.generate.return_value = MagicMock(text="0.42 — réponse", is_error=False)
    service = CounterfactualConversationSimulator(inference_engine=engine)
    provider = _override(get_container().core.counterfactual_simulator, service)
    try:
        r = c.post(
            reverse("api_counterfactual"),
            {"what_if": "Et si ?", "actual_context": []},
            format="json",
        )
    finally:
        provider.reset_last_overriding()

    assert r.status_code == 200, r.data
    assert "counterfactual_regret" in r.data
    assert _solde(user) == SOLDE - FEATURE_BX_COSTS["counterfactual"]


# --- une réponse marquée en échec n'est pas une réponse -------------------------


@pytest.mark.django_db
def test_counterfactual_does_not_sell_a_failure_text_as_an_answer(client):
    """Prod, 2026-09-19 07:20 : deux appels au 27B expirés, le simulateur a
    rendu « Échec critique : tous les moteurs LLM ont échoué » comme
    trajectoire, un regret calculé dessus, et 10 Bx débités."""
    from core.domain.entities.ai_schemas import InferenceResponse

    c, user = client
    engine = MagicMock()
    engine.generate.return_value = InferenceResponse.failure(
        "Échec critique : Tous les moteurs LLM ont échoué. Dernière erreur: timed out"
    )
    service = CounterfactualConversationSimulator(inference_engine=engine)
    provider = _override(get_container().core.counterfactual_simulator, service)
    try:
        r = c.post(
            reverse("api_counterfactual"),
            {"what_if": "Et si L avait survécu ?", "actual_context": []},
            format="json",
        )
    finally:
        provider.reset_last_overriding()

    assert r.status_code == 503, r.data
    assert r.data["error"] == "counterfactual_unavailable"
    assert _solde(user) == SOLDE


@pytest.mark.django_db
def test_tot_does_not_sell_a_failure_text_as_an_answer(client):
    from core.domain.entities.ai_schemas import InferenceResponse

    c, user = client
    engine = MagicMock()
    engine.generate.return_value = InferenceResponse.failure(
        "tous les moteurs ont échoué"
    )
    service = TreeOfThoughtsSearchService(
        inference_engine=engine, prompt_manager=MagicMock()
    )
    provider = _override(get_container().core.tree_of_thoughts_service, service)
    try:
        r = c.post(reverse("api_tot_lab"), {"query": "Pourquoi ?"}, format="json")
    finally:
        provider.reset_last_overriding()

    assert r.status_code == 503, r.data
    assert r.data["error"] == "tot_unavailable"
    assert _solde(user) == SOLDE
