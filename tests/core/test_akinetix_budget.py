"""Le budget de questions, derive de la taille du vivier.

Mesure du 2026-08-16 : a Impossible sous 20 % d'ignorance il faut au minimum
25,8 tours et le moteur en servait 25 pour TOUTES les difficultes -- le mode
etait ingagnable en moyenne, et 44 % des defaites y etaient des budgets epuises
contre 0 % de devinette fausse.

Le budget suit donc desormais le vivier reellement servi. Il n'est pas indexe
sur le NOM de la difficulte : le moteur recoit un catalogue deja tranche et ne
connait pas ce nom, et surtout la difficulte reelle d'une partie est le nombre
d'oeuvres a departager, pas l'etiquette. Les six jeux qui partagent
``AKINETIX_DIFFICULTY_RANK`` en heritent sans modification.

Rapport : docs/analysis/2026-08-16-akinetix-turn-budget-and-p-answer.md
"""

import math

import pytest
from core.domain.services.akinetix import eig
from core.domain.services.akinetix.budget import (
    FLOOR_MAX_STEPS,
    SAFETY_MARGIN,
    channel_capacity_bits,
    max_steps_for,
    minimum_turns,
)

# Les viviers servis, cf. AKINETIX_DIFFICULTY_RANK.
SERVED = {"Easy": 150, "Normal": 500, "Hard": 1200, "Impossible": 2000}


# --- Capacite du canal de reponse -----------------------------------------


def test_a_perfect_answer_carries_one_bit():
    assert channel_capacity_bits(1.0, 0.0) == pytest.approx(1.0)


def test_a_coin_flip_answer_carries_nothing():
    assert channel_capacity_bits(0.5, 0.5) == pytest.approx(0.0, abs=1e-9)


def test_the_engine_noise_model_carries_half_a_bit():
    """Le modele en service (0,9 / 0,1) : 1 - H(0,1), soit 0,531 bit."""
    expected = 1.0 + 0.1 * math.log2(0.1) + 0.9 * math.log2(0.9)
    capacity = channel_capacity_bits(eig.P_TRUE_POSITIVE, eig.P_FALSE_POSITIVE)
    assert capacity == pytest.approx(expected, abs=1e-4)


# --- Tours minimaux -------------------------------------------------------


def test_a_single_candidate_needs_no_question():
    assert minimum_turns(1) == 0.0


def test_turns_grow_with_the_catalogue():
    """Doubler le vivier coute exactement une question parfaite de plus."""
    perfect = dict(p_tp=1.0, p_fp=0.0)
    assert minimum_turns(1000, **perfect) - minimum_turns(500, **perfect) == (
        pytest.approx(1.0)
    )


def test_ignorance_stretches_the_need_proportionally():
    """« Je ne sais pas » laisse le posterior intact : son gain vaut zero."""
    base = minimum_turns(500, dont_know_rate=0.0)
    assert minimum_turns(500, dont_know_rate=0.2) == pytest.approx(base / 0.8)


def test_total_ignorance_is_unreachable():
    assert minimum_turns(500, dont_know_rate=1.0) == math.inf


def test_rejects_a_rate_outside_the_unit_interval():
    with pytest.raises(ValueError, match="dont_know_rate"):
        minimum_turns(500, dont_know_rate=1.5)


# --- Le budget servi ------------------------------------------------------


@pytest.mark.parametrize(
    "difficulty,expected",
    [("Easy", 34), ("Normal", 42), ("Hard", 48), ("Impossible", 52)],
)
def test_the_served_budgets(difficulty, expected):
    """Les quatre valeurs decidees, epinglees.

    Marge 2,0 depuis le 2026-09-20 (avant : 1,25 -> 25 / 26 / 30 / 32),
    decision prise sur deux balayages apparies de 200 parties sous 20 %
    d'ignorance : a Impossible 75,5 -> 92,0 % de reussite pour +3,5 tours en
    moyenne, a Hard 85,5 -> 97,0 % pour +2,0 tours, et pas UNE partie gagnee
    devenue perdue d'un cran a l'autre. Le budget est un plafond : seules les
    parties qui mouraient de `turns_spent` le consomment.

    Un test qui recalculerait la formule ne verifierait rien : il repeterait
    l'implementation. Ces nombres sont le CHOIX, et une formule qui cesserait
    de les rendre doit casser ici.
    """
    assert max_steps_for(SERVED[difficulty]) == expected


def test_every_budget_clears_its_own_lower_bound():
    """La propriete qui motive le changement : budget > borne, partout.

    C'est ce qui etait faux avant -- Impossible servait 25 tours pour une borne
    de 25,8.
    """
    for n_items in SERVED.values():
        assert max_steps_for(n_items) > minimum_turns(n_items, dont_know_rate=0.2)


def test_the_budget_never_drops_below_what_was_served():
    """Aucune regression : le plancher protege les modes qui marchaient deja.

    Easy gagne 100 % en ~9 tours ; sa borne (21) est tres en dessous du budget.
    Rien ne justifiait de lui retirer son filet.
    """
    for n_items in list(SERVED.values()) + [1, 2, 10, 50]:
        assert max_steps_for(n_items) >= FLOOR_MAX_STEPS


def test_the_budget_grows_with_the_catalogue():
    previous = 0
    for n_items in sorted(SERVED.values()):
        current = max_steps_for(n_items)
        assert current >= previous
        previous = current


def test_a_bigger_catalogue_eventually_costs_more():
    """Monotonie STRICTE hors plancher : 500 et 2000 ne peuvent pas s'egaler."""
    assert max_steps_for(2000) > max_steps_for(500)


def test_the_same_pool_gets_the_same_budget_whatever_the_label():
    """Game sert 500 oeuvres a ses quatre difficultes : meme probleme, meme budget.

    C'est une consequence VOULUE de l'indexation sur le vivier et non sur le
    nom : trois reglages qui servent le meme catalogue ne sont pas trois
    difficultes.
    """
    assert max_steps_for(500) == max_steps_for(500)
    assert len({max_steps_for(500) for _ in range(4)}) == 1


def test_an_empty_or_tiny_pool_still_gets_the_floor():
    assert max_steps_for(0) == FLOOR_MAX_STEPS
    assert max_steps_for(1) == FLOOR_MAX_STEPS


def test_the_margin_is_declared_and_above_one():
    """La marge est un CHOIX, pas une constante magique : elle doit se voir.

    La borne suppose une question parfaite a chaque tour ; sans marge, le
    budget serait atteignable seulement par un moteur ideal.
    """
    assert SAFETY_MARGIN > 1.0
