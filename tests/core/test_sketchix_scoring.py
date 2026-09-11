"""Le pourcentage de Sketchix : une transformation affine bornée du cosinus CCIP.

FLOOR et CEIL sont MESURÉS (scripts/sketchix_calibrate.py), pas devinés ; ici on
garde seulement la forme de la transformation et l'ordre des bornes.
"""

import math

import pytest
from core.domain.services import berrix_economy as econ
from core.domain.services.sketchix_scoring import (
    CEIL,
    FLOOR,
    cosine,
    percent_from_cosine,
)


def test_cosine_of_identical_vectors_is_one():
    assert cosine([1.0, 2.0, 3.0], [1.0, 2.0, 3.0]) == pytest.approx(1.0)


def test_cosine_of_orthogonal_vectors_is_zero():
    assert cosine([1.0, 0.0], [0.0, 1.0]) == pytest.approx(0.0)


def test_cosine_refuses_a_zero_vector():
    with pytest.raises(ValueError):
        cosine([0.0, 0.0], [1.0, 1.0])


def test_floor_is_below_ceil():
    assert FLOOR < CEIL


def test_percent_is_zero_at_floor_and_below():
    assert percent_from_cosine(FLOOR) == 0
    assert percent_from_cosine(FLOOR - 0.5) == 0


def test_percent_is_hundred_at_ceil_and_above():
    assert percent_from_cosine(CEIL) == 100
    assert percent_from_cosine(1.0) == 100


def test_percent_is_linear_between_bounds():
    mid = (FLOOR + CEIL) / 2
    assert percent_from_cosine(mid) == 50


def test_percent_uses_explicit_bounds_when_given():
    assert percent_from_cosine(0.25, floor=0.0, ceil=1.0) == 25


def test_percent_rejects_nan():
    with pytest.raises(ValueError):
        percent_from_cosine(math.nan)


def test_sketchix_score_is_priced_in_both_tables():
    assert econ.FEATURE_COMPUTE_USD["sketchix_score"] == pytest.approx(0.002)
    assert econ.FEATURE_BX_COSTS["sketchix_score"] == 6
    assert econ.FEATURE_BX_COSTS["sketchix_score"] >= econ.bx_cost_for_usd(
        econ.FEATURE_COMPUTE_USD["sketchix_score"]
    )
