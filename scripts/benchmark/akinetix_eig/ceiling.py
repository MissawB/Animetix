"""Plafond exact de reussite, independant de l'algorithme et du bruit.

Deux oeuvres qui portent EXACTEMENT le meme ensemble d'attributs sont
indistinguables par n'importe quelle suite de questions : aucune politique, si
bonne soit-elle, ne peut les separer. Face a un groupe de k oeuvres a signature
identique, le moteur en designe une et a une chance sur k d'avoir raison.

Le plafond de reussite vaut donc, exactement :

    sum_groupes (1/k) * (k/N)  =  (nombre de signatures distinctes) / N

Ce n'est ni une borne empirique ni une estimation : c'est une propriete du
CATALOGUE. Mesure le 2026-08-09, elle explique le resultat qui semblait le plus
inquietant du banc -- Game/Normal plafonne a 47,6 %, et le moteur y mesurait
47,0 % contre un oracle parfait. Le jeu n'y est pas limite par sa politique de
question, il est limite par ses donnees.

Usage :
    python scripts/benchmark/akinetix_eig/ceiling.py --media-types Anime Game
"""

import argparse
import collections
import os
import sys
from typing import Dict, FrozenSet, List, Sequence

_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
for _path in (
    _ROOT,
    os.path.join(_ROOT, "backend"),
    os.path.join(_ROOT, "backend", "api"),
):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from scripts.benchmark.akinetix_eig import catalog as catalog_mod  # noqa: E402
from scripts.benchmark.akinetix_eig.arms import parse_arm  # noqa: E402


def win_rate_ceiling(signatures: Sequence[FrozenSet[str]]) -> float:
    """Part des oeuvres qu'une politique PARFAITE pourrait identifier.

    Un catalogue vide rend 0.0 : rien a deviner n'est pas une reussite totale.
    """
    if not signatures:
        return 0.0
    return len(set(signatures)) / len(signatures)


def collision_groups(
    signatures: Sequence[FrozenSet[str]], titles: Sequence[str]
) -> List[Dict]:
    """Groupes d'oeuvres indistinguables, du plus gros au plus petit."""
    if len(signatures) != len(titles):
        raise ValueError(
            f"series non appariees : {len(signatures)} signatures, {len(titles)} titres"
        )
    by_signature: Dict[FrozenSet[str], List[str]] = collections.defaultdict(list)
    for signature, title in zip(signatures, titles, strict=True):
        by_signature[signature].append(title)
    groups = [
        {"size": len(members), "attributes": len(signature), "titles": members}
        for signature, members in by_signature.items()
        if len(members) > 1
    ]
    return sorted(groups, key=lambda g: g["size"], reverse=True)


def measure(media_type: str, difficulty: str, substrate: str = "sql") -> Dict:
    sub = catalog_mod.load_substrate(media_type, difficulty, substrate)
    from scripts.benchmark.akinetix_eig.bench import build_engine

    engine = build_engine(sub.fine_attributes, 1, parse_arm("eig"))
    items, attributes = engine._prepare_classical_data(sub.items, sub.fine_attributes)
    signatures = [
        frozenset(engine._item_attribute_set(item, sub.fine_attributes))
        for item in items
    ]
    titles = [str(item.get("title") or item.get("name")) for item in items]
    return {
        "media_type": media_type,
        "difficulty": difficulty,
        "source": sub.source,
        "items": len(items),
        "attributes": len(attributes),
        "signatures": len(set(signatures)),
        "ceiling": win_rate_ceiling(signatures),
        "worst_collisions": collision_groups(signatures, titles)[:3],
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--media-types", nargs="+", default=["Anime"])
    parser.add_argument(
        "--difficulties",
        nargs="+",
        default=sorted(catalog_mod.DIFFICULTY_RANK),
        choices=sorted(catalog_mod.DIFFICULTY_RANK),
    )
    parser.add_argument("--substrate", default="sql", choices=("sql", "json"))
    parser.add_argument("--show-collisions", action="store_true")
    args = parser.parse_args(argv)

    for media_type in args.media_types:
        for difficulty in args.difficulties:
            r = measure(media_type, difficulty, args.substrate)
            print(
                f"{r['media_type']:>6}/{r['difficulty']:<11} ({r['source']}) | "
                f"{r['items']:5} oeuvres | {r['attributes']:5} attributs | "
                f"{r['signatures']:5} signatures | plafond {r['ceiling']:6.1%}"
            )
            if args.show_collisions:
                for group in r["worst_collisions"]:
                    sample = ", ".join(group["titles"][:4])
                    print(
                        f"{'':>18}   {group['size']:3} oeuvres a "
                        f"{group['attributes']} attributs : {sample}"
                    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
