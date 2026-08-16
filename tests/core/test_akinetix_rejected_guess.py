"""Une devinette fausse ne doit pas finir la partie s'il reste des tours.

Mesuré le 2026-08-09 sur le catalogue servi : 8,0 % des parties à Normal et
10,0 % à Impossible (oracle bruité) se terminaient sur un nom FAUX prononcé dès
l'étape 5, alors que le moteur avait encore vingt tours de budget et un
posterior exploitable. Rapport :
docs/analysis/2026-08-09-akinetix-eig-prod-benchmark.md
"""

from unittest.mock import MagicMock

import numpy as np
import pytest
from core.domain.services.akinetix_engine import AkinetixEngine


@pytest.fixture
def catalog_service():
    service = MagicMock()
    service.get_akinetix_attributes.return_value = {}
    return service


@pytest.fixture
def db():
    """Quatre œuvres, attributs disjoints : chacune reste distinguable."""
    return [
        {"id": "1", "title": "Naruto", "genres": ["Action"], "tags": ["ninja"]},
        {"id": "2", "title": "One Piece", "genres": ["Adventure"], "tags": ["pirate"]},
        {"id": "3", "title": "Bleach", "genres": ["Action"], "tags": ["shinigami"]},
        {"id": "4", "title": "Nana", "genres": ["Romance"], "tags": ["musique"]},
    ]


def _guessing_state(engine, db, guess="Naruto"):
    """État de partie posé sur une devinette, comme le moteur le produit."""
    state = engine.start_game(db, mode="classical")
    probs = np.zeros(len(db))
    for index, item in enumerate(db):
        probs[index] = 0.85 if item["title"] == guess else 0.05
    state.probs = probs.tolist()
    state.ai_guess = guess
    state.game_over = True
    state.asked_attrs = ["genre:Action", "tag:ninja", "genre:Romance"]
    return state


def test_a_rejected_guess_reopens_the_game(catalog_service, db):
    engine = AkinetixEngine(catalog_service)
    state = engine.reject_guess(db, _guessing_state(engine, db))

    assert state.game_over is False
    assert state.ai_guess is None
    assert state.current_q, "le moteur doit reposer une question"


def test_the_rejected_title_is_eliminated_not_merely_deprioritised(catalog_service, db):
    """Le poser à 0 est le point : sans ça le moteur repropose le même nom."""
    engine = AkinetixEngine(catalog_service)
    state = engine.reject_guess(db, _guessing_state(engine, db))

    items, _ = engine._prepare_classical_data(db, {})
    index = next(i for i, item in enumerate(items) if item["title"] == "Naruto")
    assert state.probs[index] == pytest.approx(0.0)
    assert "Naruto" in state.rejected_guesses


def test_the_posterior_is_renormalised(catalog_service, db):
    engine = AkinetixEngine(catalog_service)
    state = engine.reject_guess(db, _guessing_state(engine, db))
    assert sum(state.probs) == pytest.approx(1.0)


def test_a_rejected_title_is_never_guessed_again(catalog_service, db):
    """Deux refus d'affilée doivent donner deux noms différents."""
    engine = AkinetixEngine(catalog_service)
    state = _guessing_state(engine, db)
    first = state.ai_guess

    state = engine.reject_guess(db, state)
    items, _ = engine._prepare_classical_data(db, {})
    second_title, _ = engine._get_classical_best_guess(items, np.array(state.probs))
    assert second_title != first


def test_the_game_really_ends_when_the_budget_is_spent(catalog_service, db):
    """Rouvrir sans budget rendrait la partie infinie.

    Le budget lu est celui de l'ETAT, pas la constante de classe : depuis le
    2026-08-16 il est derive du vivier, et un test cale sur le plancher
    cesserait de couvrir les grands catalogues sans jamais devenir rouge.
    """
    engine = AkinetixEngine(catalog_service)
    state = _guessing_state(engine, db)
    state.asked_attrs = [f"attr:{i}" for i in range(state.max_steps)]

    state = engine.reject_guess(db, state)
    assert state.game_over is True


def test_the_number_of_guesses_is_capped(catalog_service, db):
    """Sans plafond, le moteur enumererait le catalogue nom par nom."""
    engine = AkinetixEngine(catalog_service)
    state = _guessing_state(engine, db)
    for _ in range(AkinetixEngine.MAX_GUESSES):
        state.game_over = True
        state.ai_guess = state.ai_guess or "Naruto"
        state = engine.reject_guess(db, state)

    assert state.game_over is True
    assert len(state.rejected_guesses) == AkinetixEngine.MAX_GUESSES


def test_the_game_ends_when_no_candidate_survives(catalog_service):
    """Un seul candidat : le refuser ne laisse rien à proposer."""
    engine = AkinetixEngine(catalog_service)
    single = [{"id": "1", "title": "Naruto", "genres": ["Action"], "tags": ["ninja"]}]
    state = engine.start_game(single, mode="classical")
    state.probs = [1.0]
    state.ai_guess = "Naruto"
    state.game_over = True

    state = engine.reject_guess(single, state)
    assert state.game_over is True


def test_rejecting_without_a_guess_is_a_no_op(catalog_service, db):
    """Appelée hors devinette, la méthode ne doit rien casser."""
    engine = AkinetixEngine(catalog_service)
    state = engine.start_game(db, mode="classical")
    before = list(state.probs)

    state = engine.reject_guess(db, state)
    assert state.probs == before
    assert state.rejected_guesses == []


def test_a_fresh_state_carries_no_rejection(catalog_service, db):
    engine = AkinetixEngine(catalog_service)
    assert engine.start_game(db, mode="classical").rejected_guesses == []


# --- Seuil de décision, retuné parce que deviner est devenu bon marché -----


def test_the_engine_now_guesses_at_a_confidence_the_old_threshold_refused(
    catalog_service, db
):
    """0,7 de confiance déclenchait un tour de plus quand le seuil valait 0,8.

    Depuis que refuser une proposition relance le questionnement, proposer coûte
    une proposition sur trois au lieu de la partie : mesuré, le moteur devine
    0,7 à 0,8 tour plus tôt à taux de réussite inchangé.
    """
    engine = AkinetixEngine(catalog_service)
    assert engine.PROBABILITY_THRESHOLD == pytest.approx(0.6)

    state = engine.start_game(db, mode="classical")
    state.probs = [0.7, 0.1, 0.1, 0.1]
    state.asked_attrs = [f"attr:{i}" for i in range(engine.MIN_STEPS_BEFORE_GUESS)]
    state.current_attr = "genre:Action"

    # « Je ne sais pas » vaut 0,5/0,5 : le posterior reste à 0,7 sur le leader.
    state = engine.process_answer(db, state, "JE NE SAIS PAS", mode="classical")
    assert state.game_over is True
    assert state.ai_guess == "Naruto"


def test_the_minimum_number_of_questions_still_gates_the_guess(catalog_service, db):
    """Le seuil a baissé, pas le plancher de questions : sans lui le moteur
    proposerait un nom au deuxième tour sur un posterior encore plat."""
    engine = AkinetixEngine(catalog_service)
    state = engine.start_game(db, mode="classical")
    state.probs = [0.7, 0.1, 0.1, 0.1]
    state.asked_attrs = ["attr:0"]
    state.current_attr = "genre:Action"

    state = engine.process_answer(db, state, "JE NE SAIS PAS", mode="classical")
    assert state.game_over is False
