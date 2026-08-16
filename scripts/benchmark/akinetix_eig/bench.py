"""Banc apparie pour Akinetix, sur le catalogue reellement servi.

Chaque partie est jouee par TOUS les bras demandes, sur la meme cible et la
meme graine d'oracle. C'est cet appariement -- propriete du code, pas
coincidence de consommation de RNG -- qui permet McNemar et Wilcoxon plutot que
des proportions independantes dont l'erreur type ecraserait l'ecart mesure.

Un bras est une politique de question ET un reglage d'arret (cf. `arms.py`) :
la mesure a montre que la selection n'est plus le facteur limitant, les
defaites venant de la regle d'arret. Le bras `full` (meme critere que `legacy`,
sans la troncature a 200 attributs) sert a separer ce qui revient au critere de
ce qui revient au fait de regarder tout le pool.

Le dernier bras de la liste est le CANDIDAT : tous les autres lui sont compares.

Stochastique, donc hors CI ; ses fonctions pures sont testees dans
tests/benchmark/test_akinetix_eig_bench.py. Chiffres publies dans
docs/analysis/2026-08-09-akinetix-eig-prod-benchmark.md.

Usage :
    python scripts/benchmark/akinetix_eig/bench.py --arms legacy full eig --games 300
    python scripts/benchmark/akinetix_eig/bench.py --arms eig eig+resume --sweep
    python scripts/benchmark/akinetix_eig/bench.py --arms eig+resume@0.8 eig+resume@0.6
"""

import argparse
import collections
import json
import os
import random
import statistics
import sys
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
for _path in (
    _ROOT,
    os.path.join(_ROOT, "backend"),
    os.path.join(_ROOT, "backend", "api"),
):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from core.domain.services.akinetix.budget import max_steps_for  # noqa: E402

from scripts.benchmark.akinetix_eig import catalog as catalog_mod  # noqa: E402
from scripts.benchmark.akinetix_eig.arms import Arm, parse_arm  # noqa: E402
from scripts.benchmark.akinetix_eig.oracle import OracleConfig, answer  # noqa: E402
from scripts.benchmark.akinetix_eig.paired import (  # noqa: E402
    mcnemar_exact,
    paired_mean_diff_ci,
    wilcoxon_signed,
)
from scripts.benchmark.akinetix_eig.policies import (  # noqa: E402
    DEFAULT_ANSWER_RATES,
    SUBSTITUTED_POLICIES,
    make_policy,
)

DONT_KNOW_GRID = (0.0, 0.1, 0.2, 0.3)

# Grilles d'ignorance PAR ESPACE DE NOMS du joueur simule. La politique `known`
# suppose `DEFAULT_ANSWER_RATES` ; ces trois regimes disent ce que le joueur
# fait REELLEMENT, et l'ecart entre les deux est tout l'interet de la mesure :
#
# - `flat`     : pas de grille, le taux uniforme d'avant (temoin).
# - `matched`  : le joueur se comporte exactement comme le moteur le suppose.
#                Circuit ferme, donc BORNE HAUTE -- a ne jamais lire comme un
#                gain attendu en production.
# - `inverted` : les rangs sont retournes (il cite son studio, pas son genre).
#                Pire cas, qui borne le risque d'une grille fausse.
ORACLE_GRIDS = ("flat", "matched", "inverted")

# Modes de fin, pour ne pas confondre deux defaites qui n'appellent pas le meme
# correctif : un nom faux prononce trop tot n'est pas un budget epuise.
WON = "won"
WRONG_GUESS = "wrong_guess"
GUESSES_SPENT = "guesses_spent"
TURNS_SPENT = "turns_spent"
NO_QUESTION = "no_question"


@dataclass
class GameResult:
    turns: int
    won: bool
    guesses: int
    mode: str


def build_engine(fine_attributes: Dict, seed: int, arm: Arm, memoise: bool = True):
    """Moteur de jeu reel, regle selon le bras.

    Trois fonctions du moteur sont memoisees : ``_prepare_classical_data``,
    ``_item_tags`` et ``_item_attribute_set``. Toutes trois sont PURES et leurs
    entrees (catalogue, attributs fins) sont constantes le temps du banc, donc
    la memoisation ne change aucun resultat -- elle evite de recalculer, a
    chacun des 25 tours de chaque partie et pour chacun des N items, un filtrage
    de tags et une construction d'ensemble identiques.

    ``memoise=False`` existe pour que cette transparence soit PROUVEE et non
    affirmee : ``test_memoisation_does_not_change_any_outcome`` joue les memes
    parties des deux facons et compare tours et issues.
    """
    from unittest.mock import MagicMock

    from core.domain.services.akinetix_engine import AkinetixEngine

    catalog_service = MagicMock()
    catalog_service.get_akinetix_attributes.return_value = fine_attributes
    engine = AkinetixEngine(catalog_service, rng=random.Random(seed))

    # Regle d'arret : pose sur l'INSTANCE, jamais sur la classe, sinon un bras
    # contaminerait tous les suivants.
    if arm.threshold is not None:
        engine.PROBABILITY_THRESHOLD = arm.threshold
    if arm.min_steps is not None:
        engine.MIN_STEPS_BEFORE_GUESS = arm.min_steps

    if arm.policy in SUBSTITUTED_POLICIES:
        engine._propose_classical_question = make_policy(  # type: ignore[method-assign]
            engine, arm.policy
        )
    if not memoise:
        return engine

    original_prepare = engine._prepare_classical_data
    prepared: Dict[int, Tuple[List[Dict], List[str]]] = {}

    def _memoised_prepare(catalog_db, fine_attrs):
        key = id(catalog_db)
        if key not in prepared:
            prepared[key] = original_prepare(catalog_db, fine_attrs)
        return prepared[key]

    engine._prepare_classical_data = _memoised_prepare  # type: ignore[method-assign]

    original_tags = engine._item_tags
    tags_cache: Dict[int, List[str]] = {}

    def _memoised_tags(item):
        key = id(item)
        if key not in tags_cache:
            tags_cache[key] = original_tags(item)
        return tags_cache[key]

    engine._item_tags = _memoised_tags  # type: ignore[method-assign]

    original_attr_set = engine._item_attribute_set
    attr_set_cache: Dict[Tuple[int, int], set] = {}

    def _memoised_attr_set(item, fine_attrs):
        # La cle porte AUSSI la table d'attributs fins : `_start_classical_game`
        # appelle `_propose_classical_question` sans elle, donc la premiere
        # question voit un item SANS ses attributs `fine:` et les suivantes avec.
        # Une cle sur le seul item confondrait les deux et deplacerait des tours.
        key = (id(item), id(fine_attrs))
        if key not in attr_set_cache:
            attr_set_cache[key] = original_attr_set(item, fine_attrs)
        return attr_set_cache[key]

    engine._item_attribute_set = _memoised_attr_set  # type: ignore[method-assign]
    return engine


def _loss_mode(engine, state) -> str:
    # Le budget de la partie, pas celui de la classe : il varie avec la taille
    # du vivier depuis le 2026-08-16, et comparer au plancher classerait en
    # `wrong_guess` des parties qui ont simplement epuise leurs tours -- soit
    # precisement la distinction que ce banc sert a mesurer.
    if len(state.asked_attrs) >= getattr(state, "max_steps", engine.MAX_STEPS_TOTAL):
        return TURNS_SPENT
    if len(state.rejected_guesses) >= engine.MAX_GUESSES:
        return GUESSES_SPENT
    return WRONG_GUESS


def play_game(
    engine,
    db: List[Dict],
    fine_attributes: Dict,
    target: Dict,
    cfg: OracleConfig,
    seed: int,
    allow_resume: bool = False,
    max_steps: Optional[int] = None,
) -> GameResult:
    """Une partie complete contre le joueur simule.

    ``allow_resume`` reproduit ce que le joueur peut faire depuis le 2026-08-09 :
    refuser une proposition, ce qui elimine le titre et relance le
    questionnement. Sans ce drapeau, la partie s'arrete a la premiere
    proposition -- l'ancien comportement, garde pour la comparaison appariee.

    ``max_steps`` force le budget de tours au lieu de le laisser deriver du
    vivier. C'est ce qui permet de rejouer l'ancien plafond de 25 sur les memes
    cibles, donc de MESURER ce que son extension a rapporte plutot que de
    comparer deux campagnes prises a des dates differentes.
    """
    oracle_rng = random.Random(seed)
    state = engine.start_game(db, mode="classical")
    if max_steps is not None:
        state.max_steps = max_steps
    turns, guesses = 0, 0

    while True:
        if state.game_over:
            guesses += 1
            if state.ai_guess == target.get("title"):
                return GameResult(turns, True, guesses, WON)
            if not allow_resume:
                return GameResult(turns, False, guesses, _loss_mode(engine, state))
            state = engine.reject_guess(db, state)
            if state.game_over:
                return GameResult(turns, False, guesses, _loss_mode(engine, state))
            continue

        if not state.current_attr:
            return GameResult(turns, False, guesses, NO_QUESTION)

        has_attr = engine._check_attribute_instance(
            target, state.current_attr, fine_attributes
        )
        # L'attribut est passe a l'oracle pour qu'une grille d'ignorance PAR
        # ESPACE DE NOMS puisse s'appliquer. Sans grille, il est ignore et le
        # flux aleatoire est inchange -- verifie par
        # `test_without_a_grid_the_oracle_is_bit_for_bit_the_old_one`, sans
        # quoi toutes les mesures anterieures deviendraient incomparables.
        state = engine.process_answer(
            db,
            state,
            answer(has_attr, cfg, oracle_rng, state.current_attr),
            mode="classical",
        )
        turns += 1


def run_paired(
    substrate: catalog_mod.Substrate,
    cfg: OracleConfig,
    games: int,
    seed: int,
    arms: Tuple[Arm, ...],
) -> Dict:
    """Joue `games` parties avec tous les bras sur les memes cibles.

    Le DERNIER bras est le candidat ; les autres lui sont compares.
    """
    from core.domain.services.akinetix_engine import AkinetixEngine

    probe = build_engine(substrate.fine_attributes, seed, arms[-1])
    items, attributes = probe._prepare_classical_data(
        substrate.items, substrate.fine_attributes
    )
    if not items:
        raise RuntimeError(f"aucun item exploitable dans {substrate.label}")

    rng = random.Random(seed)
    plan = [(rng.randrange(len(items)), rng.randrange(2**31)) for _ in range(games)]

    results: Dict[str, List[GameResult]] = {arm.label: [] for arm in arms}
    for game_index, (target_index, oracle_seed) in enumerate(plan):
        target = items[target_index]
        for arm in arms:
            engine = build_engine(
                substrate.fine_attributes, seed * 1000 + game_index, arm
            )
            results[arm.label].append(
                play_game(
                    engine,
                    substrate.items,
                    substrate.fine_attributes,
                    target,
                    cfg,
                    oracle_seed,
                    allow_resume=arm.resume,
                    max_steps=arm.max_steps,
                )
            )

    wins = {label: [r.won for r in rs] for label, rs in results.items()}
    turns = {label: [r.turns for r in rs] for label, rs in results.items()}
    candidate = arms[-1].label

    comparisons = [
        {
            "baseline": arm.label,
            "candidate": candidate,
            "mcnemar": mcnemar_exact(wins[arm.label], wins[candidate]),
            "wilcoxon_turns": wilcoxon_signed(turns[arm.label], turns[candidate]),
            "turns_diff_ci": paired_mean_diff_ci(turns[arm.label], turns[candidate]),
        }
        for arm in arms[:-1]
    ]

    return {
        "substrate": substrate.label,
        "source": substrate.source,
        "media_type": substrate.media_type,
        "difficulty": substrate.difficulty,
        "pool_items": len(items),
        "pool_attributes": len(attributes),
        "oracle": cfg.label,
        "games": games,
        "seed": seed,
        # Le budget effectivement servi a CE vivier. Publier le plancher ici
        # rendrait les tours moyens illisibles : on ne saurait plus si 21 tours
        # sur 25 ou sur 32.
        "max_steps": max_steps_for(len(items)),
        "max_guesses": AkinetixEngine.MAX_GUESSES,
        "policies": {
            label: {
                "win_rate": sum(wins[label]) / games,
                "mean_turns": sum(turns[label]) / games,
                "mean_guesses": sum(r.guesses for r in rs) / games,
                "modes": {
                    mode: count / games
                    for mode, count in sorted(
                        collections.Counter(r.mode for r in rs).items()
                    )
                },
            }
            for label, rs in results.items()
        },
        "comparisons": comparisons,
    }


def format_rows(result: Dict) -> List[str]:
    head = (
        f"{result['media_type'][:6]:>6}/{result['difficulty']:<10} "
        f"{result['oracle']:>15} s{result['seed']}"
    )
    rows = [
        head
        + " | "
        + " | ".join(
            f"{label} {stats['win_rate']:6.1%} / {stats['mean_turns']:5.2f} t"
            for label, stats in result["policies"].items()
        )
    ]
    for comparison in result["comparisons"]:
        mcnemar, ci = comparison["mcnemar"], comparison["turns_diff_ci"]
        rows.append(
            f"{'':>{len(head)}} | {comparison['baseline']} vs {comparison['candidate']} : "
            f"McNemar p={mcnemar['p_value']:.4g} (b10={mcnemar['b10']}, b01={mcnemar['b01']}) | "
            f"tours {ci['diff']:+.2f} [{ci['lo']:+.2f}, {ci['hi']:+.2f}]"
        )
    for label, stats in result["policies"].items():
        modes = " ".join(
            f"{mode} {share:.1%}" for mode, share in stats["modes"].items()
        )
        rows.append(f"{'':>{len(head)}} | {label} : {modes}")
    return rows


def format_dispersion(results: List[Dict]) -> List[str]:
    """Dispersion inter-graine, pour ne pas publier un artefact de graine."""
    grouped: Dict[Tuple, List[Dict]] = {}
    for result in results:
        key = (result["media_type"], result["difficulty"], result["oracle"])
        grouped.setdefault(key, []).append(result)

    lines = []
    for key, group in grouped.items():
        if len(group) < 2:
            continue
        for index in range(len(group[0]["comparisons"])):
            diffs = [g["comparisons"][index]["turns_diff_ci"]["diff"] for g in group]
            comparison = group[0]["comparisons"][index]
            lines.append(
                f"{key[0][:6]:>6}/{key[1]:<10} {key[2]:>15} | "
                f"{comparison['baseline']} vs {comparison['candidate']} "
                f"sur {len(group)} graines : ecart tours moyen "
                f"{statistics.mean(diffs):+.2f}, min {min(diffs):+.2f}, "
                f"max {max(diffs):+.2f}"
            )
    return lines


def namespace_ignorance(grid: str) -> Optional[Dict[str, float]]:
    """Ce que le joueur simule ignore, espace de noms par espace de noms.

    Rend None pour `flat` : l'oracle retombe alors exactement sur son
    comportement d'avant, tirage aleatoire compris.
    """
    if grid not in ORACLE_GRIDS:
        raise ValueError(f"grille inconnue : {grid!r} (attendu {ORACLE_GRIDS})")
    if grid == "flat":
        return None
    rates = DEFAULT_ANSWER_RATES
    if grid == "matched":
        return {namespace: 1.0 - rate for namespace, rate in rates.items()}
    # `inverted` : on retourne les rangs en reappariant les taux tries a
    # l'envers, ce qui conserve la DISTRIBUTION des taux et ne change que leur
    # affectation. Une simple soustraction changerait aussi la difficulte
    # moyenne, et melangerait deux effets.
    ordered = sorted(rates, key=lambda namespace: rates[namespace])
    reversed_rates = sorted(rates.values(), reverse=True)
    return dict(zip(ordered, (1.0 - rate for rate in reversed_rates), strict=True))


def _configs(args) -> List[Tuple[str, OracleConfig]]:
    grid = namespace_ignorance(args.oracle_grid)
    if not args.sweep:
        return [
            (
                args.difficulty,
                OracleConfig(
                    regime=args.oracle,
                    dont_know_rate=args.dont_know,
                    dont_know_by_namespace=grid,
                ),
            )
        ]
    return [
        (
            difficulty,
            OracleConfig(
                regime=regime, dont_know_rate=rate, dont_know_by_namespace=grid
            ),
        )
        for difficulty in args.difficulties
        for regime in args.regimes
        for rate in args.dont_know_grid
    ]


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--games", type=int, default=300)
    parser.add_argument("--seeds", nargs="+", type=int, default=[42])
    parser.add_argument("--media-types", nargs="+", default=["Anime"])
    parser.add_argument(
        "--difficulty", default="Normal", choices=sorted(catalog_mod.DIFFICULTY_RANK)
    )
    parser.add_argument("--oracle", default="truthful", choices=("truthful", "noisy"))
    parser.add_argument("--dont-know", type=float, default=0.0)
    parser.add_argument(
        "--oracle-grid",
        default="flat",
        choices=ORACLE_GRIDS,
        help="ignorance par espace de noms du joueur simule (defaut : aucune)",
    )
    parser.add_argument("--substrate", default="sql", choices=("sql", "json"))
    parser.add_argument(
        "--arms",
        nargs="+",
        default=["legacy", "eig"],
        help="bras <politique>[+resume][@seuil][:min_questions] ; le DERNIER est le candidat",
    )
    parser.add_argument(
        "--sweep", action="store_true", help="balaye difficultes x regimes x dont_know"
    )
    parser.add_argument(
        "--difficulties",
        nargs="+",
        default=["Easy", "Normal", "Hard", "Impossible"],
        choices=sorted(catalog_mod.DIFFICULTY_RANK),
    )
    parser.add_argument(
        "--regimes",
        nargs="+",
        default=["truthful", "noisy"],
        choices=("truthful", "noisy"),
    )
    parser.add_argument(
        "--dont-know-grid",
        dest="dont_know_grid",
        nargs="+",
        type=float,
        default=list(DONT_KNOW_GRID),
    )
    parser.add_argument("--json", dest="json_out", default=None)
    args = parser.parse_args(argv)

    arms = tuple(parse_arm(label) for label in args.arms)

    substrates: Dict[Tuple[str, str], catalog_mod.Substrate] = {}
    results = []
    for media_type in args.media_types:
        for difficulty, cfg in _configs(args):
            key = (media_type, difficulty)
            if key not in substrates:
                substrates[key] = catalog_mod.load_substrate(
                    media_type=media_type,
                    difficulty=difficulty,
                    prefer=args.substrate,
                )
            for seed in args.seeds:
                result = run_paired(substrates[key], cfg, args.games, seed, arms)
                results.append(result)
                for row in format_rows(result):
                    print(row, flush=True)

    dispersion = format_dispersion(results)
    if dispersion:
        print("\n-- dispersion inter-graine --")
        for line in dispersion:
            print(line)
    if results:
        sources = sorted({r["source"] for r in results})
        print(
            f"\nsubstrat : {','.join(sources)} | n={args.games} parties par ligne "
            f"| graines {args.seeds}"
        )
    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8") as handle:
            json.dump(results, handle, indent=2, ensure_ascii=False)
        print(f"ecrit : {args.json_out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
