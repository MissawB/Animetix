"""Mesure l'apport de la selection EIG vs l'ancienne heuristique split-balance.

Simule des parties completes sur un catalogue synthetique realiste : une cible
est tiree, un oracle repond OUI/NON avec le bruit du modele (0.9/0.1), et on
compte les tours jusqu'a la bonne devinette. Hors CI (stochastique) ; les
resultats se consignent dans le message de commit.

Usage :
    python backend/scripts/benchmark_akinetix_eig.py --games 200 --items 500 --seed 42
"""

import argparse
import random
import sys
from pathlib import Path
from unittest.mock import MagicMock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.domain.services.akinetix import eig  # noqa: E402
from core.domain.services.akinetix_engine import AkinetixEngine  # noqa: E402

GENRES = [f"Genre{i}" for i in range(18)]
TAGS = [f"tag_{i}" for i in range(380)]
STUDIOS = [f"Studio{i}" for i in range(40)]


def build_catalog(n_items: int, rng: random.Random) -> list:
    """Catalogue synthetique avec la sparsite du vrai (peu de studios/tags rares)."""
    items = []
    for i in range(n_items):
        items.append(
            {
                "id": str(i),
                "title": f"Oeuvre {i}",
                "genres": rng.sample(GENRES, k=rng.randint(1, 4)),
                "micro_tags": rng.sample(TAGS, k=rng.randint(2, 10)),
                "tags": [],
                "studios": [rng.choice(STUDIOS)] if rng.random() < 0.6 else [],
                "year": rng.randint(1985, 2026),
                "metadata": {},
            }
        )
    return items


def legacy_propose(engine, items, attributes, probs, asked_attrs, fine_attrs):
    """Copie figee de l'ancienne heuristique (split-balance, tronquee a 200)."""
    candidates = [a for a in attributes if a not in asked_attrs]
    if not candidates:
        return None
    considered = candidates[:200]
    considered_set = set(considered)
    attr_to_indices = {}
    for i, item in enumerate(items):
        for attr in engine._item_attribute_set(item, fine_attrs or {}):
            if attr in considered_set:
                attr_to_indices.setdefault(attr, []).append(i)
    scored = []
    for attr in considered:
        idx = attr_to_indices.get(attr)
        p_yes = float(probs[idx].sum()) if idx else 0.0
        scored.append((attr, 1.0 - abs(p_yes - 0.5) * 2))
    scored.sort(key=lambda x: x[1], reverse=True)
    return scored[0][0] if scored else None


def play_game(engine, db, target, oracle_rng) -> tuple:
    """Retourne (tours, gagne) pour une partie contre l'oracle bruite."""
    fine_attrs = engine.catalog_service.get_akinetix_attributes()
    state = engine.start_game(db, mode="classical")
    turns = 0
    while not state.game_over:
        has_attr = engine._check_attribute_instance(
            target, state.current_attr, fine_attrs
        )
        p_yes = eig.P_TRUE_POSITIVE if has_attr else eig.P_FALSE_POSITIVE
        answer = "OUI" if oracle_rng.random() < p_yes else "NON"
        state = engine.process_answer(db, state, answer, mode="classical")
        turns += 1
    return turns, state.ai_guess == target["title"]


def run(policy: str, db, seed: int, games: int) -> tuple:
    rng = random.Random(seed)
    catalog_service = MagicMock()
    catalog_service.get_akinetix_attributes.return_value = {}
    engine = AkinetixEngine(catalog_service, rng=random.Random(seed))
    if policy == "legacy":
        # Écraser la méthode est tout l'objet du script : on compare legacy et
        # EIG sur le MÊME moteur, seule la politique de question change. Les
        # noms de paramètres reprennent ceux de la vraie méthode pour rester
        # substituables par mot-clé.
        def _legacy_policy(items, attributes, probs, asked_attrs, fine_attributes=None):
            return legacy_propose(
                engine, items, attributes, probs, asked_attrs, fine_attributes
            )

        engine._propose_classical_question = _legacy_policy  # type: ignore[method-assign]
    total_turns, wins = 0, 0
    for _ in range(games):
        target = rng.choice(db)
        turns, won = play_game(engine, db, target, random.Random(rng.random()))
        total_turns += turns
        wins += int(won)
    return total_turns / games, wins / games


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--games", type=int, default=200)
    parser.add_argument("--items", type=int, default=500)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    db = build_catalog(args.items, random.Random(args.seed))
    for policy in ("legacy", "eig"):
        avg_turns, win_rate = run(policy, db, args.seed, args.games)
        print(
            f"{policy:>6} : {avg_turns:5.1f} tours en moyenne, "
            f"{win_rate:6.1%} de reussite (n={args.games}, items={args.items})"
        )


if __name__ == "__main__":
    main()
