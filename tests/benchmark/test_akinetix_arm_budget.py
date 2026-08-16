"""Un bras peut forcer son budget de tours, pour que 25 reste comparable.

Le budget etant desormais derive du vivier, mesurer ce que le changement
rapporte exige de rejouer l'ANCIEN budget sur le MEME catalogue et les MEMES
cibles. Sans cette dimension, on ne pourrait comparer que des chiffres pris a
des dates differentes -- c'est-a-dire rien d'apparie.

Rapport : docs/analysis/2026-08-16-akinetix-turn-budget-and-p-answer.md
"""

import pytest

from scripts.benchmark.akinetix_eig.arms import Arm, parse_arm


def test_a_bare_arm_keeps_the_natural_budget():
    """Aucun suffixe : le bras laisse la partie dimensionner son budget."""
    assert parse_arm("eig").max_steps is None


@pytest.mark.parametrize("label,expected", [("eig!25", 25), ("eig+resume!32", 32)])
def test_the_budget_suffix_is_parsed(label, expected):
    assert parse_arm(label).max_steps == expected


def test_the_budget_composes_with_the_other_settings():
    arm = parse_arm("eig+resume@0.6:8!30")
    assert (arm.policy, arm.resume, arm.threshold, arm.min_steps, arm.max_steps) == (
        "eig",
        True,
        0.6,
        8,
        30,
    )


def test_the_label_round_trips():
    """La forme canonique doit se reparser : les resultats sont indexes dessus."""
    for label in ("eig", "eig!25", "eig+resume!32", "eig+resume@0.6:8!30"):
        assert parse_arm(label).label == label


def test_two_budgets_are_two_distinct_labels():
    """Sinon les deux bras s'ecraseraient dans le dictionnaire de resultats."""
    assert parse_arm("eig!25").label != parse_arm("eig!32").label


@pytest.mark.parametrize("bad", ["eig!0", "eig!-3", "eig!abc"])
def test_an_invalid_budget_is_rejected(bad):
    with pytest.raises(ValueError):
        parse_arm(bad)


def test_the_arm_is_frozen():
    with pytest.raises(Exception):
        Arm(policy="eig").max_steps = 30
