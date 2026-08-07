import pytest
from core.domain.services.guardrail_band_policy import BandPolicy


def test_three_bands_split_the_score_range():
    policy = BandPolicy(block_at=0.9, clear_below=0.2)
    assert policy.decide(0.05) == "clear"
    assert policy.decide(0.5) == "escalate"
    assert policy.decide(0.95) == "block"


def test_boundaries_are_pinned():
    """Les bornes sont un choix, pas un accident : `block_at` est inclusif,
    `clear_below` est exclusif. Un score exactement a `clear_below` escalade."""
    policy = BandPolicy(block_at=0.9, clear_below=0.2)
    assert policy.decide(0.9) == "block"
    assert policy.decide(0.2) == "escalate"
    assert policy.decide(0.19999) == "clear"


def test_search_path_has_no_escalate_band():
    """Sans clear_below (chemin recherche), il n'y a aucune destination pour
    une escalade : tout ce qui n'est pas bloque passe."""
    policy = BandPolicy(block_at=0.97)
    assert policy.decide(0.0) == "clear"
    assert policy.decide(0.96) == "clear"
    assert policy.decide(0.97) == "block"


def test_inverted_thresholds_fail_at_construction():
    with pytest.raises(ValueError, match="clear_below"):
        BandPolicy(block_at=0.2, clear_below=0.9)


@pytest.mark.parametrize("bad", [-0.1, 1.1])
def test_scores_outside_unit_interval_fail_at_construction(bad):
    with pytest.raises(ValueError, match=r"\[0, 1\]"):
        BandPolicy(block_at=bad)


def test_equal_thresholds_are_allowed():
    """clear_below == block_at supprime la bande d'escalade sans etre une erreur."""
    policy = BandPolicy(block_at=0.5, clear_below=0.5)
    assert policy.decide(0.49) == "clear"
    assert policy.decide(0.5) == "block"
