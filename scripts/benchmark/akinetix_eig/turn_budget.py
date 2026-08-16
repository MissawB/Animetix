"""Combien de questions il FAUT, au minimum absolu, pour trancher un catalogue.

Pendant du plafond de `ceiling.py`, sur l'autre ressource du jeu. Le plafond dit
quelles oeuvres sont *separables* ; la borne de tours dit si le budget de
questions permet de les separer. Toutes deux sont des proprietes du probleme --
aucune politique de selection ne descend en dessous.

Le calcul tient en trois termes :

- lever un catalogue de N oeuvres equiprobables coute ``log2(N)`` bits ;
- une reponse oui/non bruitee n'en transporte au mieux que la **capacite** du
  canal (p_tp, p_fp) -- 0,531 bit pour le modele en service (0,9 / 0,1) ;
- une reponse « je ne sais pas » laisse le posterior inchange, son gain vaut
  donc rigoureusement zero : un taux d'ignorance q etire le besoin de 1/(1-q).

C'est une borne INFERIEURE, et volontairement genereuse : elle suppose qu'a
chaque tour le moteur dispose d'un attribut dont la masse est exactement celle
qui sature le canal. Le besoin reel est superieur.

**Ce qu'elle a montre le 2026-08-16, et ce qui a change depuis.** A Impossible
(2000 oeuvres) sous 20 % d'ignorance il faut au minimum **25,8 tours**, et le
moteur en servait **25** a toutes les difficultes : le mode etait
structurellement ingagnable en moyenne. Le banc le confirmait exactement --
44 % des defaites y etaient `turns_spent` contre 0,5 % de `wrong_guess`. Le
moteur ne se trompait pas, il n'avait pas le temps de conclure, et chercher un
meilleur critere de question ne pouvait rien y faire.

Le budget suit desormais la taille du vivier (25 / 26 / 30 / 32), calcule par
``core.domain.services.akinetix.budget`` -- que ce module importe au lieu d'en
garder une copie.

Rapport : docs/analysis/2026-08-16-akinetix-turn-budget-and-p-answer.md

Usage :
    python scripts/benchmark/akinetix_eig/turn_budget.py --dont-know-grid 0 0.1 0.2 0.3
"""

import argparse
import math
import os
import sys
from typing import Dict, Optional

_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
for _path in (
    _ROOT,
    os.path.join(_ROOT, "backend"),
    os.path.join(_ROOT, "backend", "api"),
):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from core.domain.services.akinetix import eig  # noqa: E402
from core.domain.services.akinetix.budget import (  # noqa: E402
    FLOOR_MAX_STEPS,
    channel_capacity_bits,
    max_steps_for,
    minimum_turns,
)

from scripts.benchmark.akinetix_eig import catalog as catalog_mod  # noqa: E402

# La formule vivait ici quand elle ne servait qu'a mesurer. Depuis que le jeu
# dimensionne ses parties avec, elle appartient au DOMAINE
# (`core.domain.services.akinetix.budget`) et le banc l'importe : une borne
# publiee contre une formule qui n'est plus celle du moteur ne voudrait rien
# dire. Ces re-exports gardent les appelants existants valides.
__all__ = [
    "FLOOR_MAX_STEPS",
    "channel_capacity_bits",
    "max_steps_for",
    "minimum_turns",
    "verdict",
]

# Ancien nom du plancher, conserve pour les appelants du banc.
SERVED_MAX_STEPS = FLOOR_MAX_STEPS


def verdict(
    n_items: int,
    max_steps: Optional[int] = None,
    p_tp: float = eig.P_TRUE_POSITIVE,
    p_fp: float = eig.P_FALSE_POSITIVE,
    dont_know_rate: float = 0.0,
) -> Dict:
    """La borne, confrontee au budget reellement servi.

    ``max_steps`` vaut par defaut celui que le jeu servirait a ce vivier. Le
    figer au plancher rendrait le verdict FAUX depuis que le budget varie :
    Hard sous 30 % d'ignorance demande 27,5 tours et en recoit 30 -- il serait
    declare hors budget alors qu'il tient.

    ``shortfall`` est le nombre de tours qu'il faudrait AJOUTER pour rendre le
    reglage atteignable ; il vaut 0 quand le budget suffit deja.
    """
    if max_steps is None:
        max_steps = max_steps_for(n_items)
    needed = minimum_turns(n_items, p_tp, p_fp, dont_know_rate)
    reachable = needed <= max_steps
    return {
        "items": n_items,
        "max_steps": max_steps,
        "dont_know_rate": dont_know_rate,
        "bits_to_resolve": math.log2(n_items) if n_items > 1 else 0.0,
        "minimum_turns": needed,
        "reachable": reachable,
        "shortfall": 0.0 if reachable else needed - max_steps,
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--difficulties",
        nargs="+",
        default=["Easy", "Normal", "Hard", "Impossible"],
        choices=sorted(catalog_mod.DIFFICULTY_RANK),
    )
    parser.add_argument(
        "--dont-know-grid", nargs="+", type=float, default=[0.0, 0.1, 0.2, 0.3]
    )
    parser.add_argument(
        "--max-steps",
        type=int,
        default=None,
        help="force un budget unique ; par defaut, celui que le jeu sert a chaque vivier",
    )
    args = parser.parse_args(argv)

    capacity = channel_capacity_bits()
    print(
        f"capacite du canal de reponse ({eig.P_TRUE_POSITIVE} / "
        f"{eig.P_FALSE_POSITIVE}) : {capacity:.3f} bit par question\n"
    )
    print(
        f"{'difficulte':<12} {'oeuvres':>8} {'bits':>7} {'budget':>7} "
        + "".join(f"{'dk' + format(rate, 'g'):>12}" for rate in args.dont_know_grid)
    )
    for difficulty in args.difficulties:
        n_items = catalog_mod.DIFFICULTY_RANK[difficulty]
        cells = ""
        served = args.max_steps if args.max_steps else max_steps_for(n_items)
        for rate in args.dont_know_grid:
            result = verdict(n_items, served, dont_know_rate=rate)
            mark = "" if result["reachable"] else " !"
            cells += f"{result['minimum_turns']:>10.1f}{mark:<2}"
        bits = math.log2(n_items)
        print(f"{difficulty:<12} {n_items:8d} {bits:7.2f} {served:7d} {cells}")
    # ASCII pur : la console Windows par defaut est en cp1252 et mange les
    # chevrons francais, ce qui rendrait la legende du verdict illisible.
    print("\n'!' : au-dela du budget servi a ce vivier (colonne 'budget').")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
