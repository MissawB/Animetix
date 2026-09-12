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
    BOUNDS,
    CEIL,
    FLOOR,
    TARGETS,
    ScoreResult,
    SketchixScoringService,
    calibrated_styles,
    cosine,
    is_calibrated,
    percent_from_cosine,
)
from core.utils.model_registry import ANIME_CLIP_MODEL_ID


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
    """Les deux encodeurs rendent le même vecteur : ce que chaque test
    vérifie, c'est LEQUEL a été appelé, et avec quel modèle."""
    engine = MagicMock()
    engine.get_character_embedding.return_value = list(drawing_vec)
    engine.get_image_embedding.return_value = list(drawing_vec)
    store = MagicMock()
    store.get_vector.return_value = store_vec
    store.search_by_vector.return_value = top or []
    fetch = MagicMock()
    fetch.return_value.content = b"ref-bytes"
    return SketchixScoringService(engine, store, fetch=fetch), engine, store, fetch


def test_reference_vector_comes_from_the_store_without_gpu():
    svc, engine, store, fetch = _service(store_vec=[0.5, 0.5])
    assert svc.reference_vector("character", "42", image_url="https://img/ref.png") == [
        0.5,
        0.5,
    ]
    store.get_vector.assert_called_once_with("character_ccip_space", "Character:42")
    engine.get_character_embedding.assert_not_called()
    fetch.assert_not_called()


def test_reference_vector_is_encoded_when_missing_from_store():
    svc, engine, store, fetch = _service(store_vec=None, drawing_vec=(0.3, 0.4))
    assert svc.reference_vector("character", "42", image_url="https://img/ref.png") == [
        0.3,
        0.4,
    ]
    fetch.assert_called_once_with("GET", "https://img/ref.png", timeout=15)
    engine.get_character_embedding.assert_called_once_with(b"ref-bytes")
    engine.get_image_embedding.assert_not_called()


def test_score_drawing_maps_cosine_and_finds_rank():
    top = [{"id": "Character:7"}, {"id": "Character:42"}, {"id": "Character:9"}]
    svc, *_ = _service(top=top, drawing_vec=(1.0, 0.0))
    res = svc.score_drawing("character", b"png", [1.0, 0.0], "42")
    assert isinstance(res, ScoreResult)
    assert res.raw == pytest.approx(1.0)
    assert res.score == 100
    assert res.recognized_rank == 2


def test_score_drawing_rank_is_none_when_target_absent():
    svc, *_ = _service(top=[{"id": "Character:7"}], drawing_vec=(1.0, 0.0))
    assert (
        svc.score_drawing("character", b"png", [1.0, 0.0], "42").recognized_rank is None
    )


def test_score_drawing_refuses_an_empty_embedding():
    svc, *_ = _service(drawing_vec=())
    with pytest.raises(InferenceError):
        svc.score_drawing("character", b"png", [1.0, 0.0], "42")


def test_score_drawing_survives_a_broken_neighbour_search():
    """Le rang est un bonus d'explicabilité : sa panne ne doit pas coûter la note."""
    svc, _, store, _ = _service(drawing_vec=(1.0, 0.0))
    store.search_by_vector.side_effect = RuntimeError("pgvector down")
    res = svc.score_drawing("character", b"png", [1.0, 0.0], "42")
    assert res.score == 100 and res.recognized_rank is None


# --- v2 : un style = une cible (encodeur, collection, media_type) et des bornes


def test_floor_and_ceil_alias_the_character_bounds():
    """Les constantes v1 restent des alias : la calibration mesurée du style
    `character` ne doit pas diverger en silence de `BOUNDS`."""
    assert BOUNDS["character"] == (FLOOR, CEIL)


def test_targets_cover_every_style_with_the_expected_encoder():
    assert TARGETS["character"].encoder == "ccip"
    assert TARGETS["character"].collection == "character_ccip_space"
    assert TARGETS["character"].media_type == "Character"
    assert TARGETS["poster"].encoder == "clip"
    assert TARGETS["poster"].collection == "unified_clip_space"
    assert TARGETS["poster"].media_type == "Anime"
    assert TARGETS["manga"].encoder == "clip"
    assert TARGETS["manga"].collection is None
    assert TARGETS["manga"].media_type is None
    assert set(TARGETS) == set(BOUNDS)


def test_is_calibrated_follows_bounds():
    assert is_calibrated("character") is True
    assert is_calibrated("poster") is False
    assert is_calibrated("manga") is False
    assert is_calibrated("inconnu") is False


def test_calibrated_styles_lists_only_measured_styles():
    assert calibrated_styles() == ["character"]


def test_calibrated_styles_reflects_bounds_at_call_time(monkeypatch):
    monkeypatch.setitem(BOUNDS, "poster", (0.2, 0.7))
    assert calibrated_styles() == ["character", "poster"]


def test_poster_reference_comes_from_the_clip_store_without_gpu():
    svc, engine, store, fetch = _service(store_vec=[0.5, 0.5])
    assert svc.reference_vector("poster", "42", image_url="https://img/p.jpg") == [
        0.5,
        0.5,
    ]
    store.get_vector.assert_called_once_with("unified_clip_space", "Anime:42")
    engine.get_image_embedding.assert_not_called()
    engine.get_character_embedding.assert_not_called()
    fetch.assert_not_called()


def test_poster_reference_is_clip_encoded_when_missing_from_store():
    svc, engine, store, fetch = _service(store_vec=None, drawing_vec=(0.3, 0.4))
    assert svc.reference_vector("poster", "42", image_url="https://img/p.jpg") == [
        0.3,
        0.4,
    ]
    fetch.assert_called_once_with("GET", "https://img/p.jpg", timeout=15)
    engine.get_image_embedding.assert_called_once_with(
        b"ref-bytes", model_id=ANIME_CLIP_MODEL_ID
    )
    engine.get_character_embedding.assert_not_called()


def test_manga_reference_is_encoded_from_bytes_without_store_or_fetch():
    svc, engine, store, fetch = _service(drawing_vec=(0.3, 0.4))
    assert svc.reference_vector("manga", "7", image_bytes=b"panel") == [0.3, 0.4]
    engine.get_image_embedding.assert_called_once_with(
        b"panel", model_id=ANIME_CLIP_MODEL_ID
    )
    store.get_vector.assert_not_called()
    fetch.assert_not_called()


def test_reference_bytes_win_over_url_even_with_a_collection():
    """La planche manga n'a pas de collection, mais si un appelant fournit les
    octets pour un style qui en a une, on ne télécharge rien."""
    svc, engine, store, fetch = _service(store_vec=None, drawing_vec=(0.3, 0.4))
    svc.reference_vector("poster", "42", image_bytes=b"raw", image_url="https://x")
    fetch.assert_not_called()
    engine.get_image_embedding.assert_called_once_with(
        b"raw", model_id=ANIME_CLIP_MODEL_ID
    )


def test_reference_without_bytes_nor_url_is_refused():
    svc, *_ = _service(store_vec=None)
    with pytest.raises(ValueError):
        svc.reference_vector("manga", "7")


def test_reference_refuses_an_unknown_style():
    svc, *_ = _service(store_vec=[0.5, 0.5])
    with pytest.raises(ValueError):
        svc.reference_vector("inconnu", "7", image_bytes=b"x")


def test_poster_drawing_is_clip_encoded_and_ranked_in_the_clip_space(monkeypatch):
    monkeypatch.setitem(BOUNDS, "poster", (0.0, 1.0))
    top = [{"id": "Anime:9"}, {"id": "Anime:42"}]
    svc, engine, store, _ = _service(top=top, drawing_vec=(1.0, 0.0))
    res = svc.score_drawing("poster", b"png", [1.0, 0.0], "42")
    engine.get_image_embedding.assert_called_once_with(
        b"png", model_id=ANIME_CLIP_MODEL_ID
    )
    engine.get_character_embedding.assert_not_called()
    store.search_by_vector.assert_called_once_with(
        "unified_clip_space", [1.0, 0.0], limit=10
    )
    assert res.score == 100 and res.recognized_rank == 2


def test_manga_drawing_never_searches_neighbours(monkeypatch):
    monkeypatch.setitem(BOUNDS, "manga", (0.0, 1.0))
    svc, engine, store, _ = _service(drawing_vec=(1.0, 0.0))
    res = svc.score_drawing("manga", b"png", [1.0, 0.0], "7")
    engine.get_image_embedding.assert_called_once_with(
        b"png", model_id=ANIME_CLIP_MODEL_ID
    )
    store.search_by_vector.assert_not_called()
    assert res.score == 100 and res.recognized_rank is None


def test_score_drawing_uses_the_bounds_of_the_style(monkeypatch):
    """Les bornes CCIP ne valent rien pour CLIP : chaque style lit les siennes."""
    monkeypatch.setitem(BOUNDS, "poster", (0.0, 0.5))
    svc, *_ = _service(drawing_vec=(1.0, 1.0))
    # cos((1,1),(1,0)) = 0.7071 : 100 avec (0, 0.5), 51 avec (0.55, 0.86)
    assert svc.score_drawing("poster", b"png", [1.0, 0.0], "42").score == 100
    assert svc.score_drawing("character", b"png", [1.0, 0.0], "42").score == 51


def test_score_drawing_refuses_an_uncalibrated_style():
    """`BOUNDS["poster"] is None` : la vue ne doit jamais arriver ici, et si
    elle y arrive, le service refuse plutôt que d'inventer un pourcentage."""
    assert BOUNDS["poster"] is None
    svc, engine, *_ = _service(drawing_vec=(1.0, 0.0))
    with pytest.raises(ValueError):
        svc.score_drawing("poster", b"png", [1.0, 0.0], "42")
    engine.get_image_embedding.assert_not_called()
