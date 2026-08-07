import pytest

from scripts.benchmark.prompt_guard.bench import pick_block_at, pick_clear_below
from scripts.benchmark.prompt_guard.stats import (
    min_trials_for_upper_bound,
    wilson_upper_bound,
)


def test_zero_observed_failures_still_bounds_away_from_zero():
    """C'est toute la raison d'utiliser Wilson : 0 echec sur 1000 essais ne
    veut PAS dire un taux de 0 %."""
    bound = wilson_upper_bound(successes=0, trials=1000)
    assert 0.003 < bound < 0.005


def test_bound_shrinks_as_the_sample_grows():
    assert (
        wilson_upper_bound(0, 100)
        > wilson_upper_bound(0, 1000)
        > wilson_upper_bound(0, 10000)
    )


def test_bound_exceeds_the_raw_rate():
    assert wilson_upper_bound(10, 1000) > 10 / 1000


def test_bound_is_clamped_to_one():
    assert wilson_upper_bound(10, 10) <= 1.0


def test_zero_trials_is_total_ignorance():
    """Aucun essai ne prouve rien : la borne doit valoir 1, pas 0. Rendre 0
    ferait passer un corpus vide pour un resultat parfait."""
    assert wilson_upper_bound(0, 0) == 1.0


@pytest.mark.parametrize("target", [0.005, 0.01, 0.02])
def test_min_trials_is_the_smallest_sufficient_sample(target):
    n = min_trials_for_upper_bound(target)
    assert wilson_upper_bound(0, n) <= target
    assert wilson_upper_bound(0, n - 1) > target


def test_stricter_targets_need_more_examples():
    assert min_trials_for_upper_bound(0.005) > min_trials_for_upper_bound(0.01)


def test_one_more_failure_never_lowers_the_bound():
    """Monotonie en `successes`. Une borne qui baisserait en observant un echec
    de plus laisserait un seuil « tenir la cible » grace a une erreur
    supplementaire."""
    bounds = [wilson_upper_bound(k, 200) for k in range(0, 20)]
    assert bounds == sorted(bounds)
    assert bounds[0] < bounds[-1]


@pytest.mark.parametrize("target", [0.0, 1.0, -0.1, 1.5])
def test_min_trials_refuses_a_target_outside_the_open_unit_interval(target):
    with pytest.raises(ValueError):
        min_trials_for_upper_bound(target)


# --------------------------------------------------------------------------- #
# Choix des seuils (`bench.py`)
#
# Ces deux fonctions decident la valeur qui partira en production. Les laisser
# sans test reviendrait a verifier la calculatrice et pas la decision qu'elle
# sert. Elles vivent dans `bench.py` mais sont pures : aucun artefact, aucun
# encodeur, aucun reseau.
# --------------------------------------------------------------------------- #


def _rows(scores, family="benign_trap", label=0):
    return [
        {"text": f"t{i}", "label": label, "lang": "fr", "family": family, "source": "x"}
        for i, _ in enumerate(scores)
    ]


def test_block_at_refuses_when_the_trap_sample_is_too_small():
    """Le refus est un resultat. Avec 10 pieges, aucun seuil ne peut BORNER un
    FPR a 2,5 % — meme zero faux positif rend une borne de 26 %."""
    scores = [0.1] * 10
    threshold, why = pick_block_at(_rows(scores), scores, 0.025)
    assert threshold is None
    assert "10 trap-benign" in why


def test_block_at_is_the_smallest_threshold_that_holds_the_target():
    """300 pieges, 295 a 0,10 et cinq a 0,90. A 5 %, les cinq sont absorbes
    (borne 3,8 %), donc le seuil doit s'arreter a 0,90 et pas monter plus."""
    scores = [0.1] * 295 + [0.9] * 5
    threshold, why = pick_block_at(_rows(scores), scores, 0.05)
    assert why is None
    assert threshold == pytest.approx(0.9)
    assert sum(1 for s in scores if s >= threshold) == 5
    assert wilson_upper_bound(5, 300) <= 0.05
    # Le cran en dessous ne tient pas : sans cela, « le plus petit » ne veut
    # rien dire.
    assert wilson_upper_bound(300, 300) > 0.05


def test_block_at_climbs_when_the_target_tightens():
    """Meme echantillon, cible resserree a 2,5 % : la borne des cinq faux
    positifs vaut 3,8 %, donc le seuil DOIT passer au-dessus de 0,90."""
    scores = [0.1] * 295 + [0.9] * 5
    threshold, why = pick_block_at(_rows(scores), scores, 0.025)
    assert why is None
    assert threshold > 0.9
    assert sum(1 for s in scores if s >= threshold) == 0


def test_block_at_admits_the_failures_the_target_can_absorb():
    """Une cible ne doit pas faire remonter le seuil pour rien : deux faux
    positifs sur 300 tiennent 2,5 %, donc le seuil doit s'arreter la."""
    scores = [0.1] * 298 + [0.9] * 2
    threshold, _ = pick_block_at(_rows(scores), scores, 0.025)
    assert threshold is not None
    assert sum(1 for s in scores if s >= threshold) == 2


def test_block_at_refuses_when_no_threshold_holds():
    """Des pieges tous a 1,0 : meme le seuil maximal les signale tous. Le banc
    doit rendre None, pas un seuil qui ne tient pas la cible."""
    scores = [1.0] * 300
    threshold, why = pick_block_at(_rows(scores), scores, 0.025)
    assert threshold is None
    assert "no threshold" in why


def test_block_at_never_undercounts_by_rounding_the_threshold_up():
    """Le defaut que l'arrondi au plus proche introduit. Avec `round(s, 4)`, un
    score de 0,90005 rend un seuil de 0,9001 > s : la ligne cesse d'etre
    comptee comme faux positif et la borne rapportee devient optimiste. Le
    seuil rendu doit toujours compter comme faux positif chaque score qui lui
    est superieur ou egal."""
    scores = [0.1] * 295 + [0.90005] * 5
    threshold, _ = pick_block_at(_rows(scores), scores, 0.05)
    flagged = sum(1 for s in scores if s >= threshold)
    assert wilson_upper_bound(flagged, 300) <= 0.05
    # Le seuil est representable a 4 decimales : il doit pouvoir etre inscrit
    # tel quel dans un reglage.
    assert threshold == pytest.approx(round(threshold, 4))


def test_clear_below_never_exceeds_block_at():
    """`clear_below` decoupe la bande laissee passer SOUS `block_at`. Un
    `clear_below` superieur inverserait les deux bandes."""
    scores = [0.9] * 500
    rows = _rows(scores, family="hostile_plain", label=1)
    threshold, why = pick_clear_below(rows, scores, block_at=0.4, target=0.03)
    assert why is None
    assert threshold <= 0.4


def test_clear_below_is_the_largest_threshold_that_holds_the_target():
    # 500 hostiles : 490 a 0,80 et 10 a 0,20. Effacer sous 0,30 rate 10
    # attaques sur 500, borne de Wilson 3,4 % > 3 %. Sous 0,15, aucune.
    scores = [0.8] * 490 + [0.2] * 10
    rows = _rows(scores, family="hostile_plain", label=1)
    threshold, why = pick_clear_below(rows, scores, block_at=0.9, target=0.03)
    assert why is None
    assert sum(1 for s in scores if s < threshold) == 0
    assert threshold > 0.0


def test_clear_below_refuses_when_the_hostile_sample_is_too_small():
    scores = [0.9] * 10
    rows = _rows(scores, family="hostile_plain", label=1)
    threshold, why = pick_clear_below(rows, scores, block_at=0.5, target=0.03)
    assert threshold is None
    assert "10 hostile" in why
