"""Akinetix RL facturait 12 Bx pour le moteur CPU gratuit du mode classique.

Constaté le 2026-09-07 en lisant `animetix/api/games/akinetix_rl.py` :

- la vue injecte `Container.core.akinetix_service` — le service **classique**,
  celui que le mode Akinetix normal sert **gratuitement** ;
- elle prélève pourtant `FEATURE_BX_COSTS["akinetix_rl"]`, soit **12 Bx**,
  rangés dans `berrix_economy.py` sous « GPU-backed games » ;
- elle journalise `engine="akinetix-rl-agent"` avec le commentaire « simulations
  are expensive », alors qu'aucune simulation n'a lieu ;
- l'interface, elle, parle de « cerveau RL » et de « réseau neuronal ».

Un vrai `AkinetixRLService` existe (`core.domain.services.akinetix_rl_service`,
fournisseur `Container.core.akinetix_rl_env_service`, avec le
`_simulate_info_gain` qui justifierait le prix) — **mais il n'est branché nulle
part**, et son contrat diffère : ni `get_state`, ni `save_state`, et un état
rendu sous forme de `dict` là où la vue attend un modèle avec `.current_q`.

Tant qu'il n'est pas branché, la seule conduite tenable est de **ne pas faire
payer** ce qui n'est pas fourni, et de **ne pas journaliser** un moteur qui n'a
pas tourné. Ces tests tiennent cette position ; ils devront être révisés le jour
où le vrai chemin RL sera câblé, et c'est voulu : ils échoueront pour le dire.
"""

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from animetix.containers import container
from animetix.models import Profile
from dependency_injector import providers
from django.urls import reverse

# On mesure le SOLDE, pas un appel patché : `deduct_berrix` n'est plus importé
# par la vue, donc le patcher ne prouverait plus rien. Le portefeuille, lui,
# dit ce que le joueur a réellement payé — et resterait vrai si la facturation
# revenait par un autre chemin.
START_BALANCE = 100

_CAT = {"db": [{"name": "Goku"}, {"name": "Luffy"}]}


def _state(**kwargs):
    """Un état de jeu qui se sérialise comme le vrai.

    La vue rend `state.model_dump() if hasattr(state, "model_dump") else state` :
    sans `model_dump`, la réponse porte l'objet lui-même et DRF échoue sur
    « not JSON serializable » — un échec de plomberie qui masquerait ce que ces
    tests mesurent.
    """
    defaults = dict(
        current_q="Est-ce un héros ?",
        history=[],
        game_over=False,
        ai_guess=None,
        confidence=0.0,
        asked_attrs=[],
        rejected_guesses=[],
    )
    defaults.update(kwargs)
    state = SimpleNamespace(**defaults)
    state.model_dump = lambda: dict(defaults)
    return state


def _player(django_user_model, name):
    """Un joueur dont le portefeuille est approvisionné : sans solde,
    `deduct_berrix` lèverait 402 et le test passerait pour une mauvaise raison."""
    user = django_user_model.objects.create_user(name, password="x")
    Profile.objects.update_or_create(
        user=user, defaults={"wallet_balance": START_BALANCE}
    )
    return user


def _balance(user):
    return Profile.objects.get(user=user).wallet_balance


def _wiring(usage=None):
    """Les fournisseurs que la vue résout, tous mockés."""
    cat = MagicMock()
    cat.load_data.return_value = _CAT
    engine = MagicMock()
    engine.start_new_game.return_value = _state()
    engine.get_state.return_value = _state()
    engine.process_answer.return_value = _state()
    usage = usage or MagicMock()
    usage.check_quota.return_value = True
    return cat, engine, usage


@pytest.mark.django_db
def test_starting_an_rl_game_charges_nothing_while_the_rl_engine_is_not_wired(
    api_client, django_user_model
):
    """12 Bx pour le moteur que le mode classique donne gratuitement."""
    user = _player(django_user_model, "joueuse")
    api_client.force_authenticate(user=user)
    cat, engine, usage = _wiring()

    with (
        container.core.catalog_service.override(providers.Object(cat)),
        container.core.akinetix_service.override(providers.Object(engine)),
        container.infrastructure.usage_port.override(providers.Object(usage)),
    ):
        resp = api_client.post(reverse("api_akinetix_rl_start"), {}, format="json")

    assert resp.status_code == 200
    assert _balance(user) == START_BALANCE, "12 Bx prélevés pour le moteur gratuit"


@pytest.mark.django_db
def test_the_usage_log_never_claims_an_rl_agent_that_did_not_run(
    api_client, django_user_model
):
    """Un journal qui nomme un moteur absent fausse toute mesure ultérieure —
    c'est la même faute que la carte du monde d'exemple servie sans le dire."""
    user = _player(django_user_model, "joueur")
    api_client.force_authenticate(user=user)
    cat, engine, usage = _wiring()

    with (
        container.core.catalog_service.override(providers.Object(cat)),
        container.core.akinetix_service.override(providers.Object(engine)),
        container.infrastructure.usage_port.override(providers.Object(usage)),
    ):
        api_client.post(reverse("api_akinetix_rl_start"), {}, format="json")

    engines = [c.kwargs.get("engine") for c in usage.log_usage.call_args_list]
    assert engines, "la vue doit journaliser son usage"
    assert (
        "akinetix-rl-agent" not in engines
    ), "le moteur journalisé doit être celui qui a réellement tourné"


@pytest.mark.django_db
def test_answering_charges_nothing_and_does_not_claim_the_rl_agent_either(
    api_client, django_user_model
):
    """La vue de réponse porte la même étiquette mensongère que celle de départ."""
    user = _player(django_user_model, "repondeur")
    api_client.force_authenticate(user=user)
    cat, engine, usage = _wiring()

    with (
        container.core.catalog_service.override(providers.Object(cat)),
        container.core.akinetix_service.override(providers.Object(engine)),
        container.infrastructure.usage_port.override(providers.Object(usage)),
    ):
        resp = api_client.post(
            reverse("api_akinetix_rl_answer"), {"answer": "OUI"}, format="json"
        )

    assert resp.status_code == 200
    assert _balance(user) == START_BALANCE
    engines = [c.kwargs.get("engine") for c in usage.log_usage.call_args_list]
    assert "akinetix-rl-agent" not in engines
