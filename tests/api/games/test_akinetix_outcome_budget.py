"""La telemetrie doit classer l'issue sur le budget REEL de la partie.

`_session_details` distingue « budget epuise » de « nom faux » -- deux defaites
qui n'appellent pas le meme correctif, et c'est cette distinction qui a permis
d'identifier le budget comme le facteur limitant (44 % de `turns_spent` contre
0 % de `wrong_guess` a Impossible).

Depuis que le budget varie avec le vivier, la comparer a la constante de classe
la rend fausse dans le sens le plus trompeur : une partie a 2000 oeuvres qui
epuise ses 32 tours serait etiquetee `wrong_guess`, et la prochaine analyse
conclurait que le moteur se trompe de nom alors qu'il manque de temps.

Rapport : docs/analysis/2026-08-16-akinetix-turn-budget-and-p-answer.md
"""

import pytest
from animetix.api.games.akinetix import _session_details
from core.domain.entities.akinetix import AkinetixGameState


def _state(asked: int, max_steps: int, rejected=None) -> AkinetixGameState:
    return AkinetixGameState(
        asked_attrs=[f"genre:g{i}" for i in range(asked)],
        rejected_guesses=list(rejected or []),
        max_steps=max_steps,
        ai_guess="Naruto",
        confidence=0.42,
    )


PORT = {"akinetix_difficulty": "Impossible"}


def test_a_spent_extended_budget_is_reported_as_turns_spent():
    """Le coeur : 32 tours consommes sur un budget de 32, pas 25."""
    details = _session_details(_state(32, 32), False, PORT, {})
    assert details["outcome"] == "turns_spent"


def test_passing_the_old_constant_is_not_enough_to_be_out_of_turns():
    """Le symetrique, qui echouerait sur l'ancienne comparaison.

    26 questions posees avec 32 de budget : la partie n'est PAS a court de
    tours, donc la defaite est bien une devinette fausse.
    """
    details = _session_details(_state(26, 32), False, PORT, {})
    assert details["outcome"] == "wrong_guess"


def test_a_short_pool_still_reports_on_its_own_floor():
    details = _session_details(_state(25, 25), False, PORT, {})
    assert details["outcome"] == "turns_spent"


def test_a_win_is_a_win_whatever_the_budget():
    assert _session_details(_state(32, 32), True, PORT, {})["outcome"] == "ai_won"


def test_giving_up_takes_precedence_over_a_spent_budget():
    details = _session_details(_state(32, 32), False, PORT, {"give_up": True})
    assert details["outcome"] == "user_gave_up"


def test_spent_guesses_are_still_distinguished():
    details = _session_details(_state(10, 32, ["A", "B", "C"]), False, PORT, {})
    assert details["outcome"] == "guesses_spent"


@pytest.mark.parametrize("max_steps", [25, 26, 30, 32])
def test_the_budget_is_reported_so_the_analysis_can_normalise(max_steps):
    """Sans le budget servi, `questions_asked` n'est pas comparable d'un mode
    a l'autre : 26 questions sont un budget epuise a Normal et une partie a
    peine entamee a Impossible."""
    details = _session_details(_state(10, max_steps), False, PORT, {})
    assert details["max_steps"] == max_steps
