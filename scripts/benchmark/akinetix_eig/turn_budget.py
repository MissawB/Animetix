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

**Ce qu'elle a montre le 2026-08-16.** A Impossible (2000 oeuvres) sous 20 %
d'ignorance, il faut au minimum **25,8 tours** et ``MAX_STEPS_TOTAL`` en vaut
**25** : le mode est structurellement ingagnable en moyenne. Le banc le
confirme exactement -- 44 % des defaites y sont `turns_spent` contre 0,5 % de
`wrong_guess`. Le moteur ne se trompe pas, il n'a pas le temps de conclure.
Chercher un meilleur critere de question ne pouvait rien y faire.

Rapport : docs/analysis/2026-08-16-akinetix-turn-budget-and-p-answer.md

Usage :
    python scripts/benchmark/akinetix_eig/turn_budget.py --dont-know-grid 0 0.1 0.2 0.3
"""

import argparse
import math
import os
import sys
from typing import Dict

_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
for _path in (
    _ROOT,
    os.path.join(_ROOT, "backend"),
    os.path.join(_ROOT, "backend", "api"),
):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from core.domain.services.akinetix import eig  # noqa: E402

from scripts.benchmark.akinetix_eig import catalog as catalog_mod  # noqa: E402

# Budget servi. Duplique plutot qu'importe, comme DIFFICULTY_RANK l'est dans
# `catalog.py` : importer le moteur exigerait Django, et le test
# `test_the_served_budget_is_still_25` casserait si les deux divergeaient.
SERVED_MAX_STEPS = 25

# Finesse de la recherche de la masse optimale. 4001 points donnent la capacite
# a 1e-7 pres, largement en deca de ce que la borne pretend dire.
_SEARCH_POINTS = 4001


def _binary_entropy_bits(p: float) -> float:
    if p <= 0.0 or p >= 1.0:
        return 0.0
    return -(p * math.log2(p) + (1.0 - p) * math.log2(1.0 - p))


def channel_capacity_bits(
    p_tp: float = eig.P_TRUE_POSITIVE, p_fp: float = eig.P_FALSE_POSITIVE
) -> float:
    """Information maximale, en bits, qu'une reponse oui/non peut transporter.

    Capacite du canal binaire (p_tp, p_fp) : le maximum, sur la masse ``m`` de
    l'attribut interroge, de l'information mutuelle entre « la cible porte
    l'attribut » et « le joueur repond OUI ». Le maximum est cherche
    numeriquement plutot que par la forme fermee du canal asymetrique : le
    modele en service est symetrique, et une recherche sur 4001 points est
    exacte bien au-dela de la precision que cette borne revendique.

    Une capacite nulle (p_tp == p_fp) signifie que la reponse ne depend pas de
    la question : aucune suite de questions ne conclut.
    """
    best = 0.0
    for index in range(_SEARCH_POINTS):
        mass = index / (_SEARCH_POINTS - 1)
        p_yes = p_tp * mass + p_fp * (1.0 - mass)
        conditional = mass * _binary_entropy_bits(p_tp) + (
            1.0 - mass
        ) * _binary_entropy_bits(p_fp)
        best = max(best, _binary_entropy_bits(p_yes) - conditional)
    return best


def minimum_turns(
    n_items: int,
    p_tp: float = eig.P_TRUE_POSITIVE,
    p_fp: float = eig.P_FALSE_POSITIVE,
    dont_know_rate: float = 0.0,
) -> float:
    """Tours minimaux pour lever ``n_items`` hypotheses equiprobables.

    Rend ``inf`` quand la partie ne peut pas converger : joueur qui ne repond
    jamais, ou modele de reponse sans information.
    """
    if not 0.0 <= dont_know_rate <= 1.0:
        raise ValueError(f"dont_know_rate hors [0,1] : {dont_know_rate}")
    if n_items <= 1:
        return 0.0
    if dont_know_rate == 1.0:
        return math.inf
    capacity = channel_capacity_bits(p_tp, p_fp)
    if capacity <= 1e-12:
        return math.inf
    return math.log2(n_items) / ((1.0 - dont_know_rate) * capacity)


def verdict(
    n_items: int,
    max_steps: int = SERVED_MAX_STEPS,
    p_tp: float = eig.P_TRUE_POSITIVE,
    p_fp: float = eig.P_FALSE_POSITIVE,
    dont_know_rate: float = 0.0,
) -> Dict:
    """La borne, confrontee au budget reellement servi.

    ``shortfall`` est le nombre de tours qu'il faudrait AJOUTER pour rendre le
    reglage atteignable ; il vaut 0 quand le budget suffit deja.
    """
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
    parser.add_argument("--max-steps", type=int, default=SERVED_MAX_STEPS)
    args = parser.parse_args(argv)

    capacity = channel_capacity_bits()
    print(
        f"capacite du canal de reponse ({eig.P_TRUE_POSITIVE} / "
        f"{eig.P_FALSE_POSITIVE}) : {capacity:.3f} bit par question\n"
    )
    print(
        f"{'difficulte':<12} {'oeuvres':>8} {'bits':>7} "
        + "".join(f"{'dk' + format(rate, 'g'):>12}" for rate in args.dont_know_grid)
    )
    for difficulty in args.difficulties:
        n_items = catalog_mod.DIFFICULTY_RANK[difficulty]
        cells = ""
        for rate in args.dont_know_grid:
            result = verdict(n_items, args.max_steps, dont_know_rate=rate)
            mark = "" if result["reachable"] else " !"
            cells += f"{result['minimum_turns']:>10.1f}{mark:<2}"
        bits = math.log2(n_items)
        print(f"{difficulty:<12} {n_items:8d} {bits:7.2f} {cells}")
    # ASCII pur : la console Windows par defaut est en cp1252 et mange les
    # chevrons francais, ce qui rendrait la legende du verdict illisible.
    print(f"\n'!' : au-dela du budget servi ({args.max_steps} tours).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
