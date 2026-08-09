"""Banc apparie : EIG exact contre l'ancienne heuristique, sur le catalogue servi.

Chaque partie est jouee par LES DEUX politiques, sur la meme cible et la meme
graine d'oracle. C'est cet appariement -- propriete du code, pas coincidence de
consommation de RNG -- qui permet McNemar et Wilcoxon plutot que deux
proportions independantes dont l'erreur type ecraserait l'ecart mesure.

Stochastique, donc hors CI ; ses fonctions pures sont testees dans
tests/benchmark/test_akinetix_eig_bench.py. Chiffres publies dans
docs/analysis/2026-08-09-akinetix-eig-prod-benchmark.md.

Usage :
    python scripts/benchmark/akinetix_eig/bench.py --games 300 --difficulty Normal
    python scripts/benchmark/akinetix_eig/bench.py --sweep --json out.json
"""

import argparse
import json
import os
import random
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

from scripts.benchmark.akinetix_eig import catalog as catalog_mod  # noqa: E402
from scripts.benchmark.akinetix_eig.oracle import OracleConfig, answer  # noqa: E402
from scripts.benchmark.akinetix_eig.paired import (  # noqa: E402
    mcnemar_exact,
    paired_mean_diff_ci,
    wilcoxon_signed,
)
from scripts.benchmark.akinetix_eig.policies import make_legacy_policy  # noqa: E402

DONT_KNOW_GRID = (0.0, 0.1, 0.2, 0.3)


@dataclass
class GameResult:
    turns: int
    won: bool


def build_engine(fine_attributes: Dict, seed: int, policy: str, memoise: bool = True):
    """Moteur de jeu reel, avec la politique demandee.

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

    if policy == "legacy":
        engine._propose_classical_question = make_legacy_policy(  # type: ignore[method-assign]
            engine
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


def play_game(
    engine,
    db: List[Dict],
    fine_attributes: Dict,
    target: Dict,
    cfg: OracleConfig,
    seed: int,
) -> GameResult:
    """Une partie complete contre le joueur simule."""
    oracle_rng = random.Random(seed)
    state = engine.start_game(db, mode="classical")
    turns = 0
    while not state.game_over:
        if not state.current_attr:
            break
        has_attr = engine._check_attribute_instance(
            target, state.current_attr, fine_attributes
        )
        reply = answer(has_attr, cfg, oracle_rng)
        state = engine.process_answer(db, state, reply, mode="classical")
        turns += 1
    return GameResult(turns=turns, won=state.ai_guess == target.get("title"))


def run_paired(
    substrate: catalog_mod.Substrate, cfg: OracleConfig, games: int, seed: int
) -> Dict:
    """Joue `games` parties avec les deux politiques sur les memes cibles."""
    from core.domain.services.akinetix_engine import AkinetixEngine

    probe = build_engine(substrate.fine_attributes, seed, "eig")
    items, attributes = probe._prepare_classical_data(
        substrate.items, substrate.fine_attributes
    )
    if not items:
        raise RuntimeError(f"aucun item exploitable dans {substrate.label}")

    rng = random.Random(seed)
    plan = [(rng.randrange(len(items)), rng.randrange(2**31)) for _ in range(games)]

    results: Dict[str, List[GameResult]] = {"legacy": [], "eig": []}
    for game_index, (target_index, oracle_seed) in enumerate(plan):
        target = items[target_index]
        for policy in ("legacy", "eig"):
            engine = build_engine(
                substrate.fine_attributes, seed * 1000 + game_index, policy
            )
            results[policy].append(
                play_game(
                    engine,
                    substrate.items,
                    substrate.fine_attributes,
                    target,
                    cfg,
                    oracle_seed,
                )
            )

    legacy, eig_res = results["legacy"], results["eig"]
    legacy_wins = [r.won for r in legacy]
    eig_wins = [r.won for r in eig_res]
    legacy_turns = [r.turns for r in legacy]
    eig_turns = [r.turns for r in eig_res]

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
        "max_steps": AkinetixEngine.MAX_STEPS_TOTAL,
        "legacy": {
            "win_rate": sum(legacy_wins) / games,
            "mean_turns": sum(legacy_turns) / games,
        },
        "eig": {
            "win_rate": sum(eig_wins) / games,
            "mean_turns": sum(eig_turns) / games,
        },
        "mcnemar": mcnemar_exact(legacy_wins, eig_wins),
        "wilcoxon_turns": wilcoxon_signed(legacy_turns, eig_turns),
        "turns_diff_ci": paired_mean_diff_ci(legacy_turns, eig_turns),
    }


def format_row(result: Dict) -> str:
    legacy, eig_res = result["legacy"], result["eig"]
    mcnemar, ci = result["mcnemar"], result["turns_diff_ci"]
    return (
        f"{result['difficulty']:>10} | {result['oracle']:>16} | "
        f"legacy {legacy['win_rate']:6.1%} / {legacy['mean_turns']:5.2f} t | "
        f"eig {eig_res['win_rate']:6.1%} / {eig_res['mean_turns']:5.2f} t | "
        f"McNemar p={mcnemar['p_value']:.4f} (b10={mcnemar['b10']}, b01={mcnemar['b01']}) | "
        f"tours legacy-eig {ci['diff']:+.2f} [{ci['lo']:+.2f}, {ci['hi']:+.2f}]"
    )


def _configs(args) -> List[Tuple[str, OracleConfig]]:
    if not args.sweep:
        return [
            (
                args.difficulty,
                OracleConfig(regime=args.oracle, dont_know_rate=args.dont_know),
            )
        ]
    configs = []
    for difficulty in args.difficulties:
        for regime in args.regimes:
            for rate in args.dont_know_grid:
                configs.append(
                    (difficulty, OracleConfig(regime=regime, dont_know_rate=rate))
                )
    return configs


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--games", type=int, default=300)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--media-type", default="Anime")
    parser.add_argument(
        "--difficulty", default="Normal", choices=sorted(catalog_mod.DIFFICULTY_RANK)
    )
    parser.add_argument("--oracle", default="truthful", choices=("truthful", "noisy"))
    parser.add_argument("--dont-know", type=float, default=0.0)
    parser.add_argument("--substrate", default="sql", choices=("sql", "json"))
    parser.add_argument(
        "--sweep",
        action="store_true",
        help="balaye difficultes x regimes x grille dont_know",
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

    substrates: Dict[str, catalog_mod.Substrate] = {}
    results = []
    for difficulty, cfg in _configs(args):
        if difficulty not in substrates:
            substrates[difficulty] = catalog_mod.load_substrate(
                media_type=args.media_type,
                difficulty=difficulty,
                prefer=args.substrate,
            )
        substrate = substrates[difficulty]
        result = run_paired(substrate, cfg, args.games, args.seed)
        results.append(result)
        print(format_row(result), flush=True)

    if results:
        print(f"\nsubstrat : {results[0]['source']} | n={args.games} parties par ligne")
    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8") as handle:
            json.dump(results, handle, indent=2, ensure_ascii=False)
        print(f"ecrit : {args.json_out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
