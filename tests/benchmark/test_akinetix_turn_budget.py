"""La borne de tours : combien de questions il FAUT, au minimum absolu.

Pendant du plafond de reussite. Le plafond dit quelles oeuvres sont separables ;
la borne de tours dit si le budget de questions permet de les separer. Les deux
sont des proprietes du probleme, pas de la politique -- aucune selection de
question, si bonne soit-elle, ne descend en dessous.

Mesure du 2026-08-16 : a Impossible sous bruit avec 20 % d'ignorance, il faut au
minimum 25,8 tours et le moteur en a 25. C'est ce qui explique que 44 % des
defaites y soient `turns_spent` et 0,5 % seulement `wrong_guess` -- le moteur ne
se trompe pas, il n'a pas le temps de conclure.

Rapport : docs/analysis/2026-08-16-akinetix-turn-budget-and-p-answer.md
"""

import math

import pytest
from core.domain.services.akinetix import eig

from scripts.benchmark.akinetix_eig.turn_budget import (
    SERVED_MAX_STEPS,
    channel_capacity_bits,
    minimum_turns,
    verdict,
)

# --- Capacite du canal de reponse -----------------------------------------


def test_a_perfect_answer_carries_one_bit():
    """Un joueur qui ne se trompe jamais : une question = un bit, pas plus."""
    assert channel_capacity_bits(1.0, 0.0) == pytest.approx(1.0)


def test_a_coin_flip_answer_carries_nothing():
    """Si OUI est aussi probable que l'attribut soit porte ou non, zero bit."""
    assert channel_capacity_bits(0.5, 0.5) == pytest.approx(0.0, abs=1e-9)


def test_the_engine_noise_model_carries_half_a_bit():
    """Le modele en service (0,9 / 0,1) : 1 - H(0,1), soit 0,531 bit."""
    expected = 1.0 + 0.1 * math.log2(0.1) + 0.9 * math.log2(0.9)
    capacity = channel_capacity_bits(eig.P_TRUE_POSITIVE, eig.P_FALSE_POSITIVE)
    assert capacity == pytest.approx(expected, abs=1e-4)
    assert capacity == pytest.approx(0.531, abs=1e-3)


def test_capacity_falls_as_noise_rises():
    """Monotonie : plus le joueur se trompe, moins sa reponse informe."""
    capacities = [channel_capacity_bits(p, 1 - p) for p in (1.0, 0.9, 0.8, 0.7, 0.6)]
    assert capacities == sorted(capacities, reverse=True)


def test_capacity_is_symmetric_under_relabelling():
    """Repondre systematiquement a l'envers informe autant : seul l'ecart compte."""
    assert channel_capacity_bits(0.9, 0.1) == pytest.approx(
        channel_capacity_bits(0.1, 0.9)
    )


# --- Tours minimaux -------------------------------------------------------


def test_a_single_candidate_needs_no_question():
    """Rien a lever : zero bit, donc zero tour."""
    assert minimum_turns(1) == 0.0


def test_turns_grow_with_the_catalogue():
    """Doubler le vivier coute exactement une question parfaite de plus."""
    perfect = dict(p_tp=1.0, p_fp=0.0)
    assert minimum_turns(1000, **perfect) - minimum_turns(500, **perfect) == (
        pytest.approx(1.0)
    )


def test_ignorance_stretches_the_budget_proportionally():
    """Une question sur cinq sans reponse : il en faut 1/(1-0,2) fois plus.

    C'est exact et non approche : « je ne sais pas » laisse le posterior
    inchange, son gain vaut donc rigoureusement zero.
    """
    base = minimum_turns(500, dont_know_rate=0.0)
    assert minimum_turns(500, dont_know_rate=0.2) == pytest.approx(base / 0.8)


def test_total_ignorance_is_unreachable():
    """Un joueur qui ne repond jamais : aucun budget ne suffit."""
    assert minimum_turns(500, dont_know_rate=1.0) == math.inf


def test_a_useless_answer_model_is_unreachable():
    """Capacite nulle : meme sans ignorance, la partie ne converge pas."""
    assert minimum_turns(500, p_tp=0.5, p_fp=0.5) == math.inf


def test_rejects_a_rate_outside_the_unit_interval():
    with pytest.raises(ValueError, match="dont_know_rate"):
        minimum_turns(500, dont_know_rate=1.5)


# --- Le verdict qui a motive la mesure ------------------------------------


def test_impossible_under_noise_exceeds_the_served_budget():
    """Le resultat du 2026-08-16, encode : 2000 oeuvres, dk 0,2, budget 25."""
    result = verdict(2000, max_steps=25, dont_know_rate=0.2)
    assert result["minimum_turns"] == pytest.approx(25.8, abs=0.1)
    assert result["reachable"] is False


def test_normal_under_the_same_noise_still_fits():
    """A 500 oeuvres le meme joueur reste dans le budget -- d'ou 82 % de reussite."""
    result = verdict(500, max_steps=25, dont_know_rate=0.2)
    assert result["minimum_turns"] == pytest.approx(21.1, abs=0.1)
    assert result["reachable"] is True


def test_the_verdict_reports_the_shortfall():
    """Combien de tours manquent : ce qu'il faudrait ajouter pour rendre jouable."""
    result = verdict(2000, max_steps=25, dont_know_rate=0.3)
    assert result["shortfall"] == pytest.approx(result["minimum_turns"] - 25)
    assert result["shortfall"] > 0


def test_a_reachable_budget_has_no_shortfall():
    assert verdict(150, max_steps=25, dont_know_rate=0.1)["shortfall"] == 0.0


def test_the_floor_is_the_one_the_engine_enforces():
    """`SERVED_MAX_STEPS` est desormais le PLANCHER, plus le budget servi.

    Depuis le 2026-08-16 chaque partie fige le sien d'apres la taille de son
    vivier ; ce 25 ne vaut plus que pour les petits catalogues et les parties
    ouvertes avant le changement. Le garde reste utile : publier une borne
    contre un plancher qui aurait bouge ne voudrait rien dire.
    """
    from core.domain.services.akinetix_engine import AkinetixEngine

    assert SERVED_MAX_STEPS == AkinetixEngine.MAX_STEPS_TOTAL


def test_the_bench_and_the_engine_share_one_budget_formula():
    """Le banc n'a plus sa copie : il importe celle du domaine.

    Une formule dupliquee ici mesurerait un jeu qui n'existe pas.
    """
    from core.domain.services.akinetix import budget as domain_budget

    from scripts.benchmark.akinetix_eig import turn_budget

    assert turn_budget.minimum_turns is domain_budget.minimum_turns
    assert turn_budget.max_steps_for is domain_budget.max_steps_for
