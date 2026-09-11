"""Le pourcentage de Sketchix : une transformation affine bornée du cosinus CCIP.

FLOOR et CEIL sont MESURÉS (scripts/sketchix_calibrate.py), pas devinés ; ici on
garde seulement la forme de la transformation et l'ordre des bornes.
"""

import math
from unittest.mock import MagicMock

import pytest
from core.domain.exceptions import InferenceError
from core.domain.services import berrix_economy as econ
from core.domain.services.sketchix_scoring import (
    CEIL,
    FLOOR,
    ScoreResult,
    SketchixScoringService,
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


def _service(store_vec=None, top=None, drawing_vec=(1.0, 0.0)):
    engine = MagicMock()
    engine.get_character_embedding.return_value = list(drawing_vec)
    store = MagicMock()
    store.get_vector.return_value = store_vec
    store.search_by_vector.return_value = top or []
    fetch = MagicMock()
    fetch.return_value.content = b"ref-bytes"
    return SketchixScoringService(engine, store, fetch=fetch), engine, store, fetch


def test_reference_vector_comes_from_the_store_without_gpu():
    svc, engine, store, fetch = _service(store_vec=[0.5, 0.5])
    assert svc.reference_vector("42", "https://img/ref.png") == [0.5, 0.5]
    store.get_vector.assert_called_once_with("character_ccip_space", "Character:42")
    engine.get_character_embedding.assert_not_called()
    fetch.assert_not_called()


def test_reference_vector_is_encoded_when_missing_from_store():
    svc, engine, store, fetch = _service(store_vec=None, drawing_vec=(0.3, 0.4))
    assert svc.reference_vector("42", "https://img/ref.png") == [0.3, 0.4]
    fetch.assert_called_once_with("GET", "https://img/ref.png", timeout=15)
    engine.get_character_embedding.assert_called_once_with(b"ref-bytes")


def test_score_drawing_maps_cosine_and_finds_rank():
    top = [{"id": "Character:7"}, {"id": "Character:42"}, {"id": "Character:9"}]
    svc, *_ = _service(top=top, drawing_vec=(1.0, 0.0))
    res = svc.score_drawing(b"png", [1.0, 0.0], "42")
    assert isinstance(res, ScoreResult)
    assert res.raw == pytest.approx(1.0)
    assert res.score == 100
    assert res.recognized_rank == 2


def test_score_drawing_rank_is_none_when_target_absent():
    svc, *_ = _service(top=[{"id": "Character:7"}], drawing_vec=(1.0, 0.0))
    assert svc.score_drawing(b"png", [1.0, 0.0], "42").recognized_rank is None


def test_score_drawing_refuses_an_empty_embedding():
    svc, *_ = _service(drawing_vec=())
    with pytest.raises(InferenceError):
        svc.score_drawing(b"png", [1.0, 0.0], "42")


def test_score_drawing_survives_a_broken_neighbour_search():
    """Le rang est un bonus d'explicabilité : sa panne ne doit pas coûter la note."""
    svc, _, store, _ = _service(drawing_vec=(1.0, 0.0))
    store.search_by_vector.side_effect = RuntimeError("pgvector down")
    res = svc.score_drawing(b"png", [1.0, 0.0], "42")
    assert res.score == 100 and res.recognized_rank is None
