"""Tests du module EIG (sélection de question par gain d'information exact).

Espace d'hypothèses fini => EIG bayésien calculable en forme fermée, sans LLM
(spec docs/specs/2026-08-06-akinetix-eig-selection-design.md).
"""

import math
import random

import numpy as np
import pytest
from core.domain.services.akinetix import eig


@pytest.fixture
def uniform4():
    """Posterior uniforme sur 4 candidats."""
    return np.full(4, 0.25)


def test_total_entropy_uniform(uniform4):
    assert eig.total_entropy(uniform4) == pytest.approx(math.log(4))


def test_total_entropy_ignores_zeros():
    probs = np.array([0.5, 0.5, 0.0])
    assert eig.total_entropy(probs) == pytest.approx(math.log(2))


def test_attribute_aggregates(uniform4):
    agg = eig.attribute_aggregates(uniform4, {"genre:Action": [0, 1], "tag:ninja": [3]})
    m, h = agg["genre:Action"]
    assert m == pytest.approx(0.5)
    assert h == pytest.approx(-2 * 0.25 * math.log(0.25))
    m, h = agg["tag:ninja"]
    assert m == pytest.approx(0.25)


def test_eig_perfect_split_no_noise_is_log2(uniform4):
    """Split 50/50, réponses parfaites : on gagne exactement 1 bit."""
    h_total = eig.total_entropy(uniform4)
    gain = eig.expected_information_gain(0.5, h_total / 2, h_total, p_tp=1.0, p_fp=0.0)
    assert gain == pytest.approx(math.log(2))


def test_eig_noise_reduces_gain(uniform4):
    """Avec le bruit 0.9/0.1 le gain reste positif mais < 1 bit."""
    h_total = eig.total_entropy(uniform4)
    noisy = eig.expected_information_gain(0.5, h_total / 2, h_total)
    assert 0.0 < noisy < math.log(2)


def test_eig_degenerate_attribute_is_zero(uniform4):
    """Attribut possédé par tous (ou personne) : aucune information."""
    h_total = eig.total_entropy(uniform4)
    assert eig.expected_information_gain(1.0, h_total, h_total) == pytest.approx(
        0.0, abs=1e-9
    )
    assert eig.expected_information_gain(0.0, 0.0, h_total) == pytest.approx(
        0.0, abs=1e-9
    )


def test_eig_balanced_split_beats_lopsided(uniform4):
    """Le split 2/2 domine le split 1/3 (le coeur du chantier)."""
    h_total = eig.total_entropy(uniform4)
    h_item = -0.25 * math.log(0.25)
    balanced = eig.expected_information_gain(0.5, 2 * h_item, h_total)
    lopsided = eig.expected_information_gain(0.25, h_item, h_total)
    assert balanced > lopsided


def test_eig_never_negative():
    rng = random.Random(42)
    for _ in range(50):
        n = rng.randint(2, 30)
        raw = np.array([rng.random() for _ in range(n)])
        probs = raw / raw.sum()
        members = [i for i in range(n) if rng.random() < 0.5]
        h_total = eig.total_entropy(probs)
        m = float(probs[members].sum()) if members else 0.0
        # h_partial = contribution partielle -sum(p*log p), pas entropie normalisée :
        h_p = (
            float(-(probs[members] * np.log(probs[members])).sum()) if members else 0.0
        )
        assert eig.expected_information_gain(m, h_p, h_total) >= -1e-12


def test_select_question_stays_in_band():
    scores = {"a": 1.0, "b": 0.95, "c": 0.5, "d": 0.1}
    rng = random.Random(0)
    picked = {eig.select_question(scores, rng) for _ in range(50)}
    assert picked == {"a", "b"}


def test_select_question_deterministic_with_seed():
    scores = {"a": 1.0, "b": 0.95, "c": 0.5}
    assert eig.select_question(scores, random.Random(7)) == eig.select_question(
        scores, random.Random(7)
    )


def test_select_question_empty_returns_none():
    assert eig.select_question({}, random.Random(0)) is None


def test_select_question_all_zero_scores_picks_any():
    scores = {"a": 0.0, "b": 0.0}
    assert eig.select_question(scores, random.Random(0)) in {"a", "b"}


# --- Repondabilite : le joueur ne peut pas repondre a tout ----------------


def test_answerability_scales_the_gain_exactly(uniform4):
    """Une reponse "je ne sais pas" laisse le posterior INCHANGE (0,5/0,5).

    Son gain vaut donc exactement zero, et l'EIG d'une question est celui de sa
    reponse informative pondere par la probabilite de l'obtenir.
    """
    h_total = eig.total_entropy(uniform4)
    full = eig.expected_information_gain(0.5, h_total / 2, h_total)
    partial = eig.expected_information_gain(0.5, h_total / 2, h_total, p_answer=0.7)
    assert partial == pytest.approx(0.7 * full)


def test_answerability_of_zero_yields_no_gain(uniform4):
    h_total = eig.total_entropy(uniform4)
    assert eig.expected_information_gain(
        0.5, h_total / 2, h_total, p_answer=0.0
    ) == pytest.approx(0.0)


def test_uniform_answerability_changes_no_choice(uniform4):
    """LE point a connaitre avant d'y toucher.

    Un taux d'ignorance identique pour tous les attributs multiplie tous les
    scores par la meme constante : l'ordre est intact, donc la selection ne
    bouge pas d'un pouce. Ce parametre n'a d'effet que s'il VARIE d'un
    attribut a l'autre.
    """
    h_total = eig.total_entropy(uniform4)
    h_item = -0.25 * math.log(0.25)
    masses = [(0.5, 2 * h_item), (0.25, h_item), (0.75, 3 * h_item)]

    plain = {
        str(i): eig.expected_information_gain(m, h, h_total)
        for i, (m, h) in enumerate(masses)
    }
    damped = {
        str(i): eig.expected_information_gain(m, h, h_total, p_answer=0.6)
        for i, (m, h) in enumerate(masses)
    }
    order = sorted(plain, key=lambda k: plain[k], reverse=True)
    assert sorted(damped, key=lambda k: damped[k], reverse=True) == order


def test_answerability_can_demote_an_unanswerable_question(uniform4):
    """Ce pour quoi le parametre existe : une question mieux placee mais que le
    joueur ne saura pas trancher doit pouvoir passer derriere."""
    h_total = eig.total_entropy(uniform4)
    h_item = -0.25 * math.log(0.25)
    # Le split parfait domine le split 1/3 tant que les deux sont repondables.
    balanced = eig.expected_information_gain(0.5, 2 * h_item, h_total)
    lopsided = eig.expected_information_gain(0.25, h_item, h_total)
    assert balanced > lopsided
    # Studio quasi jamais connu contre genre toujours connu : l'ordre s'inverse.
    assert eig.expected_information_gain(
        0.5, 2 * h_item, h_total, p_answer=0.2
    ) < eig.expected_information_gain(0.25, h_item, h_total, p_answer=1.0)


def test_answerability_out_of_range_is_rejected(uniform4):
    h_total = eig.total_entropy(uniform4)
    with pytest.raises(ValueError):
        eig.expected_information_gain(0.5, h_total / 2, h_total, p_answer=1.4)
    with pytest.raises(ValueError):
        eig.expected_information_gain(0.5, h_total / 2, h_total, p_answer=-0.1)
