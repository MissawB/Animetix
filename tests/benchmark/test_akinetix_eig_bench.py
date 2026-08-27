"""Fonctions pures du banc Akinetix EIG (substrat de production).

Le banc lui-meme est stochastique et reste hors CI ; ce qui est teste ici, ce
sont ses pieces deterministes : les regimes d'oracle, les tests apparies et le
tranchage du catalogue. Spec :
docs/specs/2026-08-09-akinetix-eig-prod-benchmark-design.md
"""

import random

import numpy as np
import pytest

from scripts.benchmark.akinetix_eig.catalog import (
    DIFFICULTY_RANK,
    slice_by_difficulty,
)
from scripts.benchmark.akinetix_eig.oracle import (
    DONT_KNOW,
    NO,
    YES,
    OracleConfig,
    answer,
)
from scripts.benchmark.akinetix_eig.paired import (
    mcnemar_exact,
    paired_mean_diff_ci,
    wilcoxon_signed,
)

# --- Oracle ---------------------------------------------------------------


def test_truthful_oracle_has_no_randomness():
    """Regime sans parametre invente : le catalogue est la reponse."""
    cfg = OracleConfig(regime="truthful")
    assert answer(True, cfg, random.Random(0)) == YES
    assert answer(False, cfg, random.Random(0)) == NO
    # Meme reponse quelle que soit la graine : aucun alea n'entre en jeu.
    for seed in range(20):
        assert answer(True, cfg, random.Random(seed)) == YES


def test_noisy_oracle_matches_the_engine_likelihood():
    """Le regime `noisy` est le modele que le moteur SUPPOSE : p_tp / p_fp."""
    cfg = OracleConfig(regime="noisy", p_tp=0.9, p_fp=0.1)
    rng = random.Random(1234)
    yes_on_member = sum(answer(True, cfg, rng) == YES for _ in range(4000))
    yes_on_other = sum(answer(False, cfg, rng) == YES for _ in range(4000))
    assert yes_on_member / 4000 == pytest.approx(0.9, abs=0.02)
    assert yes_on_other / 4000 == pytest.approx(0.1, abs=0.02)


def test_noisy_oracle_degenerates_to_truthful_without_noise():
    cfg = OracleConfig(regime="noisy", p_tp=1.0, p_fp=0.0)
    rng = random.Random(7)
    assert all(answer(True, cfg, rng) == YES for _ in range(50))
    assert all(answer(False, cfg, rng) == NO for _ in range(50))


def test_dont_know_rate_is_honoured():
    cfg = OracleConfig(regime="truthful", dont_know_rate=0.25)
    rng = random.Random(99)
    answers = [answer(True, cfg, rng) for _ in range(4000)]
    assert answers.count(DONT_KNOW) / 4000 == pytest.approx(0.25, abs=0.02)


def test_zero_dont_know_rate_never_fires():
    cfg = OracleConfig(regime="truthful", dont_know_rate=0.0)
    rng = random.Random(3)
    assert DONT_KNOW not in {answer(True, cfg, rng) for _ in range(500)}


def test_dont_know_leaves_the_posterior_untouched():
    """La grille `dont_know` ne vaut que si l'ignorance n'informe pas le moteur.

    C'est une assertion sur le MOTEUR, pas sur l'oracle : elle casserait si la
    table de vraisemblance cessait de mapper cette reponse sur 0.5/0.5.
    """
    from unittest.mock import MagicMock

    from core.domain.services.akinetix_engine import AkinetixEngine

    engine = AkinetixEngine(MagicMock())
    items = [
        {"id": "1", "genres": ["Action"]},
        {"id": "2", "genres": ["Romance"]},
        {"id": "3", "genres": ["Action"]},
    ]
    probs = np.array([0.5, 0.3, 0.2])
    mapped = engine.ANSWER_MAPPING[DONT_KNOW]
    updated = engine._update_classical_probs(items, probs, "genre:Action", mapped, {})
    np.testing.assert_allclose(updated, probs)


# --- Tests apparies -------------------------------------------------------


def test_mcnemar_ignores_concordant_pairs():
    """Seules les paires ou les deux politiques different portent l'information."""
    a = [True, True, False, False]
    b = [True, True, False, False]
    result = mcnemar_exact(a, b)
    assert result["n_discordant"] == 0
    assert result["p_value"] == 1.0


def test_mcnemar_symmetric_discordance_is_not_significant():
    a = [True] * 3 + [False] * 3
    b = [False] * 3 + [True] * 3
    result = mcnemar_exact(a, b)
    assert result["b10"] == 3 and result["b01"] == 3
    assert result["p_value"] == pytest.approx(1.0)


def test_mcnemar_exact_value_on_a_hand_computed_case():
    """5 discordances toutes du meme cote : p = 2 x 0.5^5 = 0.0625."""
    a = [True] * 5
    b = [False] * 5
    result = mcnemar_exact(a, b)
    assert result["b10"] == 5 and result["b01"] == 0
    assert result["p_value"] == pytest.approx(0.0625)


def test_mcnemar_counts_the_direction_correctly():
    """b01 compte les parties que seule la politique B gagne."""
    a = [False, False, True]
    b = [True, True, True]
    result = mcnemar_exact(a, b)
    assert result["b01"] == 2
    assert result["b10"] == 0


def test_wilcoxon_detects_a_systematic_shift():
    a = list(range(1, 13))
    b = [x - 1 for x in a]
    result = wilcoxon_signed(a, b)
    assert result["n_nonzero"] == 12
    assert result["p_value"] < 0.05


def test_wilcoxon_on_identical_series_is_not_significant():
    """scipy refuse une serie de differences toutes nulles : on rend p = 1."""
    a = [3, 4, 5, 6]
    result = wilcoxon_signed(a, list(a))
    assert result["n_nonzero"] == 0
    assert result["p_value"] == 1.0


def test_paired_ci_contains_zero_for_identical_policies():
    a = [10, 12, 14, 9, 11]
    result = paired_mean_diff_ci(a, list(a))
    assert result["diff"] == 0.0
    assert result["lo"] <= 0.0 <= result["hi"]


def test_paired_ci_excludes_zero_on_a_consistent_gap():
    a = [20, 21, 19, 20, 22, 18, 20, 21, 19, 20]
    b = [x - 3 for x in a]
    result = paired_mean_diff_ci(a, b)
    assert result["diff"] == pytest.approx(3.0)
    assert result["lo"] > 0.0


def test_paired_helpers_reject_mismatched_lengths():
    """Un appariement casse doit lever, pas produire un chiffre silencieux."""
    with pytest.raises(ValueError):
        mcnemar_exact([True], [True, False])
    with pytest.raises(ValueError):
        wilcoxon_signed([1], [1, 2])
    with pytest.raises(ValueError):
        paired_mean_diff_ci([1], [1, 2])


# --- Catalogue ------------------------------------------------------------


def test_difficulty_slice_matches_the_served_ranks():
    """Les bornes sont celles de AKINETIX_DIFFICULTY_RANK, pas des inventions."""
    from animetix.services import AKINETIX_DIFFICULTY_RANK

    assert DIFFICULTY_RANK == AKINETIX_DIFFICULTY_RANK


def test_slice_keeps_the_popularity_order_and_the_count():
    db = [{"id": str(i)} for i in range(3000)]
    sliced = slice_by_difficulty(db, "Normal")
    assert len(sliced) == 500
    assert [item["id"] for item in sliced] == [str(i) for i in range(500)]


def test_slice_is_capped_by_the_catalogue_size():
    db = [{"id": str(i)} for i in range(80)]
    assert len(slice_by_difficulty(db, "Impossible")) == 80


def test_unknown_difficulty_is_rejected():
    with pytest.raises(ValueError):
        slice_by_difficulty([{"id": "1"}], "Impossible+")


# --- Politiques -----------------------------------------------------------


def test_the_truncation_alone_can_hide_the_best_question():
    """Le bras `full` existe pour separer le critere de la troncature.

    Construction : tout le vocabulaire posable (225 attributs), dont 224
    possedes par TOUS les items (donc sans pouvoir discriminant) et un seul, en
    derniere position, qui partage le catalogue en deux moities exactes.
    `legacy` s'arrete a 200 et ne peut pas le voir ; `full` le trouve. Si ce
    test tombait, la comparaison publiee attribuerait au gain d'information un
    ecart qui vient de la troncature.

    Les etiquettes viennent du lexique et non de noms fabriques : la masse d'un
    attribut se mesure sur ce que les fiches derivent reellement, et un
    « tag:Tag042 » ne derive plus rien depuis que le pool est filtre.
    """
    from unittest.mock import MagicMock

    from core.domain.services.akinetix import lexicon
    from core.domain.services.akinetix_engine import AkinetixEngine

    from scripts.benchmark.akinetix_eig.policies import balanced_propose

    engine = AkinetixEngine(MagicMock())
    all_tags = sorted({lexicon.canonical("tag", t) for t in lexicon.TAGS})
    all_genres = sorted({lexicon.canonical("genre", g) for g in lexicon.GENRES})
    splitter = all_tags[-1]
    useless = [t for t in all_tags if t != splitter]
    items = [
        {
            "id": str(i),
            "tags": useless + ([splitter] if i < 10 else []),
            "genres": all_genres,
            "studios": [],
        }
        for i in range(20)
    ]
    attributes = sorted(
        [f"genre:{g}" for g in all_genres] + [f"tag:{t}" for t in useless + [splitter]]
    )
    probs = np.full(20, 1.0 / 20)

    truncated = balanced_propose(engine, items, attributes, probs, set(), {}, cap=200)
    untruncated = balanced_propose(
        engine, items, attributes, probs, set(), {}, cap=None
    )

    assert attributes.index(f"tag:{splitter}") >= 200
    assert untruncated == f"tag:{splitter}"
    assert truncated != f"tag:{splitter}"


def test_the_native_policy_is_not_substitutable():
    """`eig` est le comportement du moteur : rien ne doit etre substitue."""
    from unittest.mock import MagicMock

    from core.domain.services.akinetix_engine import AkinetixEngine

    from scripts.benchmark.akinetix_eig.policies import make_policy

    with pytest.raises(ValueError):
        make_policy(AkinetixEngine(MagicMock()), "eig")


# --- Memoisation ----------------------------------------------------------


def _toy_catalog(size: int = 40) -> list:
    """Petit catalogue avec des attributs correles, comme le vrai."""
    rng = random.Random(11)
    genres = ["Action", "Romance", "Comedy", "Drama", "Fantasy"]
    tags = [f"Tag{i}" for i in range(24)]
    studios = [f"Studio{i}" for i in range(6)]
    return [
        {
            "id": str(i),
            "title": f"Oeuvre {i}",
            "genres": rng.sample(genres, k=rng.randint(1, 3)),
            "tags": rng.sample(tags, k=rng.randint(2, 6)),
            "micro_tags": [],
            "studios": [rng.choice(studios)],
            "year": rng.randint(1988, 2025),
        }
        for i in range(size)
    ]


@pytest.mark.parametrize("policy", ["legacy", "eig"])
@pytest.mark.parametrize("with_fine", [False, True])
def test_memoisation_does_not_change_any_outcome(policy, with_fine):
    """Le banc memoise trois fonctions pures du moteur pour tenir la grille.

    Si cette optimisation deplacait ne serait-ce qu'un tour, tous les chiffres
    publies seraient ceux d'un autre moteur que celui qui est servi.

    ``with_fine`` n'est pas decoratif : ``_start_classical_game`` propose la
    premiere question SANS passer les attributs fins, les tours suivants AVEC.
    Un cache indexe sur le seul item confond ces deux vues et deplace des tours
    -- c'est exactement le defaut que ce parametre a attrape.
    """
    from scripts.benchmark.akinetix_eig.arms import parse_arm
    from scripts.benchmark.akinetix_eig.bench import build_engine, play_game

    db = _toy_catalog()
    fine = (
        {
            str(i): {"porte_une_epee": i % 3 == 0, "est_un_lyceen": i % 4 == 0}
            for i in range(0, 40, 2)
        }
        if with_fine
        else {}
    )
    cfg = OracleConfig(regime="noisy", dont_know_rate=0.1)
    for game_index in range(6):
        target = db[game_index * 5]
        outcomes = []
        for memoise in (True, False):
            engine = build_engine(
                fine, seed=100 + game_index, arm=parse_arm(policy), memoise=memoise
            )
            outcomes.append(play_game(engine, db, fine, target, cfg, seed=game_index))
        assert (
            outcomes[0] == outcomes[1]
        ), f"{policy}, fine={with_fine}, partie {game_index}"


# --- Bras (politique + regle d'arret) -------------------------------------


def test_arm_labels_round_trip():
    """La forme canonique doit se relire : c'est elle qui nomme les colonnes."""
    from scripts.benchmark.akinetix_eig.arms import parse_arm

    for label in (
        "eig",
        "legacy",
        "full",
        "eig+resume",
        "eig+resume@0.6",
        "legacy@0.9:8",
    ):
        assert parse_arm(label).label == label


def test_arm_parses_every_component():
    from scripts.benchmark.akinetix_eig.arms import parse_arm

    arm = parse_arm("eig+resume@0.65:3")
    assert arm.policy == "eig"
    assert arm.resume is True
    assert arm.threshold == pytest.approx(0.65)
    assert arm.min_steps == 3


def test_arm_defaults_to_the_engine_settings():
    """Sans @ ni :, le bras ne doit RIEN imposer -- sinon le bras de reference
    ne serait plus le moteur servi."""
    from scripts.benchmark.akinetix_eig.arms import parse_arm

    arm = parse_arm("eig")
    assert arm.threshold is None
    assert arm.min_steps is None
    assert arm.resume is False


@pytest.mark.parametrize(
    "label", ["nope", "eig@0", "eig@1.5", "eig:-1", "eig@abc", "eig:x", "resume"]
)
def test_malformed_arms_are_rejected(label):
    from scripts.benchmark.akinetix_eig.arms import parse_arm

    with pytest.raises(ValueError):
        parse_arm(label)


# --- Poursuite apres une proposition refusee ------------------------------


def _forced_guess_engine(fine, arm):
    """Moteur qui propose des la premiere occasion (seuil au plancher)."""
    from scripts.benchmark.akinetix_eig.bench import build_engine

    return build_engine(fine, seed=5, arm=arm)


def test_without_resume_a_wrong_guess_ends_the_game():
    """L'ancien comportement, garde comme terme de comparaison appariee."""
    from scripts.benchmark.akinetix_eig.arms import parse_arm
    from scripts.benchmark.akinetix_eig.bench import WON, play_game

    db = _toy_catalog()
    arm = parse_arm("eig@0.05:1")  # devine des le premier tour
    result = play_game(
        _forced_guess_engine({}, arm),
        db,
        {},
        db[7],
        OracleConfig(regime="truthful"),
        seed=1,
        allow_resume=False,
    )
    assert result.guesses == 1
    if result.mode != WON:
        assert result.won is False


def test_resume_lets_the_engine_propose_again():
    """Le coeur de la livraison : une proposition refusee n'arrete plus tout."""
    from scripts.benchmark.akinetix_eig.arms import parse_arm
    from scripts.benchmark.akinetix_eig.bench import play_game

    db = _toy_catalog()
    arm = parse_arm("eig+resume@0.05:1")
    result = play_game(
        _forced_guess_engine({}, arm),
        db,
        {},
        db[7],
        OracleConfig(regime="truthful"),
        seed=1,
        allow_resume=True,
    )
    # Soit il finit par tomber juste, soit il a bien consomme ses propositions :
    # dans les deux cas il en a fait PLUS d'une, ce qui etait impossible avant.
    assert result.guesses > 1 or result.won


def test_resume_never_exceeds_the_guess_budget():
    from core.domain.services.akinetix_engine import AkinetixEngine

    from scripts.benchmark.akinetix_eig.arms import parse_arm
    from scripts.benchmark.akinetix_eig.bench import play_game

    db = _toy_catalog()
    arm = parse_arm("eig+resume@0.05:1")
    for seed in range(6):
        result = play_game(
            _forced_guess_engine({}, arm),
            db,
            {},
            db[seed * 6],
            OracleConfig(regime="noisy"),
            seed=seed,
            allow_resume=True,
        )
        assert result.guesses <= AkinetixEngine.MAX_GUESSES


def test_the_arm_settings_never_leak_onto_the_class():
    """Poser le seuil sur la CLASSE contaminerait tous les bras suivants."""
    from core.domain.services.akinetix_engine import AkinetixEngine

    from scripts.benchmark.akinetix_eig.arms import parse_arm
    from scripts.benchmark.akinetix_eig.bench import build_engine

    before = (
        AkinetixEngine.PROBABILITY_THRESHOLD,
        AkinetixEngine.MIN_STEPS_BEFORE_GUESS,
    )
    tuned = build_engine({}, seed=1, arm=parse_arm("eig@0.42:2"))
    assert tuned.PROBABILITY_THRESHOLD == pytest.approx(0.42)
    assert tuned.MIN_STEPS_BEFORE_GUESS == 2
    assert (
        AkinetixEngine.PROBABILITY_THRESHOLD,
        AkinetixEngine.MIN_STEPS_BEFORE_GUESS,
    ) == before

    plain = build_engine({}, seed=1, arm=parse_arm("eig"))
    assert plain.PROBABILITY_THRESHOLD == before[0]
    assert plain.MIN_STEPS_BEFORE_GUESS == before[1]


# --- Plafond exact du catalogue -------------------------------------------


def test_ceiling_is_one_when_every_work_is_unique():
    from scripts.benchmark.akinetix_eig.ceiling import win_rate_ceiling

    signatures = [frozenset({f"tag:{i}"}) for i in range(10)]
    assert win_rate_ceiling(signatures) == pytest.approx(1.0)


def test_ceiling_counts_a_collision_group_once():
    """Cinq oeuvres a signature identique : une chance sur cinq, donc 1/5."""
    from scripts.benchmark.akinetix_eig.ceiling import win_rate_ceiling

    assert win_rate_ceiling([frozenset({"tag:a"})] * 5) == pytest.approx(0.2)


def test_ceiling_mixes_unique_works_and_collisions():
    from scripts.benchmark.akinetix_eig.ceiling import win_rate_ceiling

    signatures = [
        frozenset({"a"}),
        frozenset({"a"}),
        frozenset({"b"}),
        frozenset({"c"}),
    ]
    assert win_rate_ceiling(signatures) == pytest.approx(3 / 4)


def test_empty_catalogue_is_not_a_perfect_score():
    from scripts.benchmark.akinetix_eig.ceiling import win_rate_ceiling

    assert win_rate_ceiling([]) == 0.0


def test_collision_groups_are_ordered_and_exclude_singletons():
    from scripts.benchmark.akinetix_eig.ceiling import collision_groups

    signatures = [
        frozenset({"a"}),
        frozenset({"a"}),
        frozenset({"a"}),
        frozenset({"b"}),
        frozenset({"b"}),
        frozenset({"c"}),
    ]
    titles = ["A1", "A2", "A3", "B1", "B2", "C1"]
    groups = collision_groups(signatures, titles)
    assert [g["size"] for g in groups] == [3, 2]
    assert groups[0]["titles"] == ["A1", "A2", "A3"]
    assert all(g["size"] > 1 for g in groups)


def test_collision_groups_reject_mismatched_lengths():
    from scripts.benchmark.akinetix_eig.ceiling import collision_groups

    with pytest.raises(ValueError):
        collision_groups([frozenset({"a"})], ["A", "B"])
