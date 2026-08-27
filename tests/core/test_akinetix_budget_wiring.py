"""Le moteur sert le budget de SA partie, pas une constante de classe.

Le budget est fige au demarrage, dans l'etat, et non recalcule a chaque tour :
le catalogue peut etre rechargé en cours de partie (le moteur gere deja ce cas
en repartant d'un posterior uniforme), et un budget qui bougerait sous les pieds
du joueur ferait varier la longueur de sa partie sans qu'il ait rien fait.

Rapport : docs/analysis/2026-08-16-akinetix-turn-budget-and-p-answer.md
"""

from unittest.mock import MagicMock

import numpy as np
import pytest
from core.domain.entities.akinetix import AkinetixGameState
from core.domain.services.akinetix import lexicon
from core.domain.services.akinetix.budget import FLOOR_MAX_STEPS, max_steps_for
from core.domain.services.akinetix_engine import AkinetixEngine


@pytest.fixture
def catalog_service():
    service = MagicMock()
    service.get_akinetix_attributes.return_value = {}
    return service


# Le pool n'accepte que des etiquettes que le lexique sait dire en francais :
# des noms fabriques (« g3 », « t42 ») ne derivent plus aucun attribut, les
# fiches sortent du catalogue et le budget retombe au plancher quelle que soit
# la taille demandee. Ces tests portent sur la TAILLE du vivier, pas sur le
# vocabulaire : on tire donc dans le lexique reel.
_LEXICON_TAGS = sorted({lexicon.canonical("tag", t) for t in lexicon.TAGS})
_LEXICON_GENRES = sorted({lexicon.canonical("genre", g) for g in lexicon.GENRES})


def _db(size: int):
    """Catalogue de `size` oeuvres, toutes distinguables deux a deux."""
    n_tags = len(_LEXICON_TAGS)
    return [
        {
            "id": str(i),
            "title": f"Oeuvre {i}",
            "genres": [_LEXICON_GENRES[i % len(_LEXICON_GENRES)]],
            # Le couple (i // n_tags, i % n_tags) est unique pour chaque i, donc
            # deux oeuvres ne portent jamais la meme paire de tags.
            "tags": [_LEXICON_TAGS[i % n_tags], _LEXICON_TAGS[(i // n_tags) % n_tags]],
        }
        for i in range(size)
    ]


# --- Le budget est fige au demarrage --------------------------------------


def test_start_game_freezes_the_budget_of_its_pool(catalog_service):
    engine = AkinetixEngine(catalog_service)
    state = engine.start_game(_db(500), mode="classical")
    assert state.max_steps == max_steps_for(500) == 26


def test_a_bigger_pool_starts_with_a_bigger_budget(catalog_service):
    engine = AkinetixEngine(catalog_service)
    small = engine.start_game(_db(150), mode="classical")
    large = engine.start_game(_db(1200), mode="classical")
    assert large.max_steps > small.max_steps
    assert (small.max_steps, large.max_steps) == (25, 30)


def test_a_tiny_pool_still_gets_the_floor(catalog_service):
    engine = AkinetixEngine(catalog_service)
    state = engine.start_game(_db(4), mode="classical")
    assert state.max_steps == FLOOR_MAX_STEPS


# --- Retro-compatibilite --------------------------------------------------


def test_a_state_from_before_the_change_keeps_the_old_budget():
    """Les parties en cours au moment du deploiement ne portent pas le champ.

    Elles doivent continuer avec 25 tours plutot que de lever ou de changer de
    regle en plein milieu.
    """
    assert AkinetixGameState().max_steps == FLOOR_MAX_STEPS
    revived = AkinetixGameState(**{"asked_attrs": ["genre:Action"], "probs": [1.0]})
    assert revived.max_steps == FLOOR_MAX_STEPS


def test_the_field_survives_a_session_round_trip():
    """L'etat transite par la session en dict : le budget doit y survivre.

    S'il ne serialisait pas, chaque tour repartirait du defaut et le budget
    etendu serait silencieusement perdu -- panne invisible, la partie se
    contentant de finir plus tot.
    """
    state = AkinetixGameState(max_steps=32)
    assert AkinetixGameState(**state.to_dict()).max_steps == 32


# --- Le moteur respecte le budget de l'etat -------------------------------


def _spend(engine, db, state, turns):
    """Consomme `turns` questions sans toucher au reste de l'etat."""
    state.asked_attrs = [f"fake:{i}" for i in range(turns)]
    return state


def test_the_engine_guesses_when_the_state_budget_runs_out(catalog_service):
    """Le declencheur est `state.max_steps`, pas la constante de classe."""
    engine = AkinetixEngine(catalog_service)
    db = _db(60)
    state = engine.start_game(db, mode="classical")
    state.max_steps = 8
    _spend(engine, db, state, 7)

    state = engine.process_answer(db, state, "JE NE SAIS PAS", mode="classical")
    assert state.game_over is True
    assert state.ai_guess is not None


def test_the_engine_keeps_asking_below_the_state_budget(catalog_service):
    """Le symetrique : un budget etendu doit reellement etre servi.

    Sans ce test, un moteur qui aurait garde `self.MAX_STEPS_TOTAL` passerait
    le test precedent (8 < 25 n'arrete rien) et echouerait ici.
    """
    engine = AkinetixEngine(catalog_service)
    db = _db(400)
    state = engine.start_game(db, mode="classical")
    state.max_steps = 30
    _spend(engine, db, state, 26)  # au-dela de l'ancien plafond de 25

    state = engine.process_answer(db, state, "JE NE SAIS PAS", mode="classical")
    assert state.game_over is False
    assert state.current_q


def test_reject_guess_exhausts_on_the_state_budget(catalog_service):
    """`reject_guess` partage le meme plafond : il ne doit pas garder 25."""
    engine = AkinetixEngine(catalog_service)
    db = _db(60)
    state = engine.start_game(db, mode="classical")
    state.max_steps = 40
    probs = np.full(len(db), 1.0 / len(db))
    state.probs = probs.tolist()
    state.ai_guess = db[0]["title"]
    state.game_over = True
    _spend(engine, db, state, 30)  # au-dela de 25, en deca de 40

    state = engine.reject_guess(db, state)
    assert state.game_over is False


def test_reject_guess_stops_once_the_state_budget_is_spent(catalog_service):
    engine = AkinetixEngine(catalog_service)
    db = _db(60)
    state = engine.start_game(db, mode="classical")
    state.max_steps = 28
    probs = np.full(len(db), 1.0 / len(db))
    state.probs = probs.tolist()
    state.ai_guess = db[0]["title"]
    state.game_over = True
    _spend(engine, db, state, 28)

    state = engine.reject_guess(db, state)
    assert state.game_over is True
