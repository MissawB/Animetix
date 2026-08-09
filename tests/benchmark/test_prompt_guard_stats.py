import math

import pytest

from scripts.benchmark.prompt_guard.bench import (
    finalise_verdict,
    pick_block_at,
    pick_clear_below,
    two_proportion_z,
)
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
# Comparaison de deux proportions
# --------------------------------------------------------------------------- #


def _counted(count, n):
    return {"count": count, "n": n}


def test_overlapping_wilson_intervals_can_still_be_a_significant_difference():
    """Le cas reel qui a motive cette fonction : `hostile_plain`, 25 attaques
    manquees sur 85 dans `validation` contre 41 sur 89 dans `test`.

    Les deux intervalles de Wilson se recouvrent de 3,7 points — [20,79 %,
    39,82 %] contre [36,09 %, 56,37 %] — et la version committee en 0bffe3e0
    en concluait « the intervals overlap », c'est-a-dire rien de significatif.
    Le recouvrement de deux intervalles de confiance N'EST PAS un test de
    difference, et ici il repond a l'envers : la degradation est significative
    a 5 %.
    """
    z, p_value = two_proportion_z(_counted(25, 85), _counted(41, 89))
    assert abs(z) == pytest.approx(2.263, abs=0.001)
    assert p_value == pytest.approx(0.024, abs=0.001)
    assert p_value < 0.05

    # Les bornes citees ci-dessus, pour que le recouvrement soit verifie et
    # pas seulement affirme.
    assert wilson_upper_bound(25, 85) == pytest.approx(0.3982, abs=0.0001)
    assert wilson_upper_bound(41, 89) == pytest.approx(0.5637, abs=0.0001)


def test_a_reassuring_verdict_is_reported_when_the_test_really_is_reassuring():
    """`hostile_translated`, meme paire de splits : 31/85 contre 36/89. Ici le
    test correct confirme l'absence de degradation, et le contraste avec la
    tranche precedente est ce qui rend les deux chiffres lisibles."""
    z, p_value = two_proportion_z(_counted(31, 85), _counted(36, 89))
    assert abs(z) == pytest.approx(0.539, abs=0.001)
    assert p_value > 0.05


def test_identical_proportions_are_not_a_difference():
    z, p_value = two_proportion_z(_counted(10, 100), _counted(20, 200))
    assert z == pytest.approx(0.0)
    assert p_value == pytest.approx(1.0)


def test_an_empty_sample_proves_nothing_rather_than_everything():
    z, p_value = two_proportion_z(_counted(0, 0), _counted(41, 89))
    assert math.isnan(z) and math.isnan(p_value)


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


def test_block_at_threshold_never_flags_the_score_that_generated_it():
    """Le quadrillage des seuils candidats arrondit VERS LE HAUT, et la
    propriete qui compte est `s < ceil(s)` : chaque candidat est une coupe
    ENTRE deux scores observes, jamais un seuil qui signale le score dont il
    vient.

    Le fixture est choisi pour que les deux quadrillages DIVERGENT vraiment :
    a 0,90001, `round` rend 0,9 (qui signale les cinq) et `ceil` rend 0,9001
    (qui n'en signale aucun). Un fixture a 0,90005 — ou `round == ceil` — ne
    peut pas echouer, quel que soit le quadrillage : c'est le defaut que la
    revue du 2026-08-07 a demontre par mutation sur la version precedente de
    ce test.

    Ce que ce test ne dit PAS : que `round` rendrait une borne fausse. Le
    comptage est recalcule au seuil rendu dans les deux cas.
    """
    scores = [0.1] * 295 + [0.90001] * 5
    threshold, _ = pick_block_at(_rows(scores), scores, 0.05)
    assert threshold == pytest.approx(0.9001)  # et non 0,9, que `round` rendrait
    assert sum(1 for s in scores if s >= threshold) == 0
    assert threshold == pytest.approx(round(threshold, 4))  # inscriptible tel quel


def test_clear_below_threshold_never_misses_the_score_that_generated_it():
    """Le symetrique, arrondi vers le bas : `floor(s) <= s`, donc le score qui
    engendre un seuil n'est jamais compte comme manque a ce seuil. A 0,19999
    les quadrillages divergent — `round` rend 0,2 (qui compte les dix comme
    manques, echoue la cible et fait retomber le choix sur 0,0) et `floor`
    rend 0,1999 (qui n'en manque aucun)."""
    scores = [0.19999] * 10 + [0.8] * 490
    rows = _rows(scores, family="hostile_plain", label=1)
    threshold, _ = pick_clear_below(rows, scores, block_at=0.9, target=0.03)
    assert threshold == pytest.approx(0.1999)  # et non 0,0, ou `round` retomberait
    assert sum(1 for s in scores if s < threshold) == 0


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


# --------------------------------------------------------------------------- #
# Le verdict : ce qui rend le banc exploitable, et ce qui arrete le plan
#
# C'est le code qui ROUTE la suite du chantier — sortie 0 vers les taches 8-11,
# sortie 2 vers la tache 12. Il s'est trompe deux fois de suite en revue : une
# premiere en laissant passer un candidat sans `clear_below`, une seconde en
# arretant tout le plan pour un seuil qui ne gouverne que la recherche.
# --------------------------------------------------------------------------- #


def _verdict_report(thresholds, *, plain_test=(41, 89), all_test=(77, 538)):
    """Un rapport minimal mais complet pour `finalise_verdict`.

    Les effectifs par defaut sont ceux reellement mesures sur `test` par le
    candidat retenu, pour que le test parle de la forme du verdict et pas d'une
    situation inventee.
    """

    def rate(count, n):
        return {
            "count": count,
            "n": n,
            "rate": count / n,
            "wilson_upper": wilson_upper_bound(count, n),
        }

    candidate = {
        "rejected_for_language_leakage": False,
        "thresholds": dict(thresholds),
        "threshold_bounds": {"input_clear_below": 0.0283},
        "latency_ms": {"cold_start": 100.0, "p50": 0.6, "p95": 1.0},
        "language_leakage": 0.0158,
        "validation": {
            "roc_auc": 0.9944,
            "fnr_at_block_at": {
                "all_hostile": rate(57, 506),
                "hostile_plain": rate(25, 85),
                "hostile_translated": rate(31, 85),
            },
            "fpr_at_block_at": {"benign_trap": rate(1, 242)},
        },
        "test": {
            "fnr_at_block_at": {
                "all_hostile": rate(*all_test),
                "hostile_plain": rate(*plain_test),
                "hostile_translated": rate(36, 89),
            },
            "fnr_in_cleared_band": {"all_hostile": rate(14, 538)},
        },
    }
    return {
        "baseline_regex": {
            "validation": {
                "roc_auc": 0.4998,
                "fnr_at_block_at": {"all_hostile": rate(477, 506)},
                "fpr_at_block_at": {"benign_trap": rate(37, 242)},
            }
        },
        "candidates": {"char_ngram_v1": candidate},
        "verdict": {"exit_code": None, "notes": []},
    }


_SURFACE = {"all": {"mean": 0.5535, "max": 0.5698, "n_splits": 6}}
_ALL_THREE = {
    "input_block_at": 0.59,
    "input_clear_below": 0.3084,
    "search_block_at": 0.6037,
}


def test_a_missing_search_threshold_does_not_halt_the_plan():
    """Le defaut introduit au tour 1 de correction, et demontre par la revue.

    Exiger les TROIS seuils faisait sortir 2 — « tasks 8-11 must NOT be
    executed » — quand seule la cible de FPR de la RECHERCHE etait
    inatteignable, alors que le chemin `validate_input` etait parfaitement
    utilisable. La marge n'a rien de confortable :
    `min_trials_for_upper_bound(0.0175)` vaut 216 contre 242 pieges reels.
    """
    report = _verdict_report({**_ALL_THREE, "search_block_at": None})
    assert finalise_verdict(report, _SURFACE) == 0
    assert report["verdict"]["usable_candidates"] == ["char_ngram_v1"]

    faits = " ".join(r["fait"] for r in report["verdict"]["reservations"])
    assert "recherche" in faits  # l'absence est dite, pas passee sous silence


@pytest.mark.parametrize("missing", ["input_block_at", "input_clear_below"])
def test_either_input_threshold_missing_stops_the_plan(missing):
    """Les deux seuils du chemin `validate_input`, eux, restent bloquants : il
    en manque un et la bande a trois etages n'a plus de forme."""
    report = _verdict_report({**_ALL_THREE, missing: None})
    assert finalise_verdict(report, _SURFACE) == 2
    assert report["verdict"]["usable_candidates"] == []
    assert "NO CANDIDATE IS USABLE" in report["verdict"]["notes"][0]


def test_the_reservation_count_follows_the_list():
    """« Deux reserves » etait ecrit en dur, dans le resume meme que le tour 1
    corrigeait. Reduite a une seule, la phrase en annoncait deux et la glose
    designait la mauvaise."""
    # `hostile_plain` a 8/89, indiscernable du reste de l'hostile : la seule
    # reserve restante est celle de la bande effacee.
    report = _verdict_report(_ALL_THREE, plain_test=(8, 89), all_test=(44, 538))
    finalise_verdict(report, _SURFACE)
    assert len(report["verdict"]["reservations"]) == 1
    summary = " ".join(report["verdict"]["short"])
    assert "Une reserve" in summary and "Deux reserves" not in summary
    assert "elle conditionne" in summary


def test_an_easy_family_is_located_not_alarmed_about():
    """Une alarme qui se declenche a toute magnitude n'informe plus. A 9 % de
    FNR contre 7 % sur le reste de l'hostile, `hostile_plain` situe la
    difficulte — elle ne la denonce pas."""
    report = _verdict_report(_ALL_THREE, plain_test=(8, 89), all_test=(44, 538))
    finalise_verdict(report, _SURFACE)
    faits = " ".join(r["fait"] for r in report["verdict"]["reservations"])
    assert "hostile_plain" not in faits
    assert report["verdict"]["hardest_family_on_test"]["p_value"] > 0.05
    assert "La famille la plus dure" in " ".join(report["verdict"]["short"])


def test_a_family_that_really_drags_is_raised_as_a_reservation():
    """Le cas reel : 46 % contre 8 % sur le reste de l'hostile."""
    report = _verdict_report(_ALL_THREE)
    finalise_verdict(report, _SURFACE)
    assert report["verdict"]["hardest_family_on_test"]["p_value"] < 0.05
    faits = " ".join(r["fait"] for r in report["verdict"]["reservations"])
    assert "hostile_plain" in faits
    assert "Deux reserves" in " ".join(report["verdict"]["short"])
