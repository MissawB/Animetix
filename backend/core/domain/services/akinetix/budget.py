"""Combien de questions une partie peut poser, selon la taille de son vivier.

Le budget était une constante unique — 25 tours, quelle que soit la difficulté.
La mesure du 2026-08-16 a montré que ce nombre était **en dessous du minimum
théorique** aux difficultés hautes : à Impossible sous 20 % d'ignorance il faut
au moins **25,8** tours. Le mode n'était pas difficile, il était ingagnable en
moyenne, et cela se voyait dans les modes de fin — **44 % de budgets épuisés
contre 0 % de devinette fausse** : le moteur ne se trompait pas, il n'avait pas
le temps de conclure.

**Le budget suit le vivier, pas l'étiquette.** Trois raisons :

- le moteur reçoit un catalogue **déjà tranché** et ne connaît pas le nom de la
  difficulté — l'indexer sur ce nom obligerait à le propager depuis la vue à
  travers le service et le moteur, pour une information qu'il possède déjà ;
- la difficulté **réelle** d'une partie est le nombre d'œuvres à départager.
  Le catalogue Game ne compte que 500 entrées : ses quatre réglages servent le
  même vivier, donc le même problème, donc le même budget ;
- les six jeux qui partagent ``AKINETIX_DIFFICULTY_RANK`` en héritent sans
  qu'aucun ait à être modifié.

Le calcul tient en trois termes, tous exacts :

- lever un catalogue de N œuvres équiprobables coûte ``log2(N)`` bits ;
- une réponse oui/non bruitée n'en transporte au mieux que la **capacité** du
  canal (p_tp, p_fp) — 0,531 bit pour le modèle en service (0,9 / 0,1) ;
- « je ne sais pas » laisse le posterior inchangé, donc son gain vaut
  rigoureusement zéro : un taux d'ignorance q étire le besoin de ``1/(1-q)``.

``minimum_turns`` en est une borne **inférieure**, et volontairement généreuse :
elle suppose qu'à chaque tour le moteur dispose d'un attribut dont la masse
sature le canal. D'où la marge de sécurité appliquée par ``max_steps_for``.

Rapport : docs/analysis/2026-08-16-akinetix-turn-budget-and-p-answer.md
"""

import math

from . import eig

# Budget historique, désormais un PLANCHER. Easy gagne 100 % en ~9 tours et sa
# borne (21) est très en dessous : rien ne justifiait de lui retirer son filet,
# et un plancher garantit qu'aucun mode ne régresse.
FLOOR_MAX_STEPS = 25

# Taux d'ignorance de référence. C'est le régime central de la grille du banc
# (0 / 0,1 / 0,2 / 0,3) et celui sur lequel toutes les mesures publiées portent.
# Dimensionner sur 0 supposerait un joueur omniscient ; sur 0,3, on paierait
# des questions que presque personne ne pose.
REFERENCE_DONT_KNOW_RATE = 0.2

# Marge au-dessus de la borne. 1,25 du 2026-08-16 (calée sur Normal : 25 tours
# pour une borne de 21,1 donnaient 82 %) ; **2,0 depuis le 2026-09-20**, sur
# deux balayages appariés de 200 parties sous 20 % d'ignorance (bras !N du
# banc, données dans docs/analysis/data/2026-09-20-akinetix-turn-budget-*.json) :
# à Impossible 32 → 52 tours fait passer la réussite de 75,5 à 92,0 % pour
# +3,5 tours en moyenne, à Hard 30 → 48 de 85,5 à 97,0 % pour +2,0 tours, et
# d'un cran à l'autre pas UNE partie gagnée n'est devenue perdue. Le budget est
# un plafond : seules les parties qui mouraient de `turns_spent` le consomment,
# les autres finissent au même tour qu'avant. Pas de plateau observé jusqu'à
# 2,0 ; au-delà, non mesuré.
SAFETY_MARGIN = 2.0

# Finesse de la recherche de la masse optimale. 4001 points donnent la capacité
# à 1e-7 près, très en deçà de ce que cette borne prétend dire.
_SEARCH_POINTS = 4001


def _binary_entropy_bits(p: float) -> float:
    if p <= 0.0 or p >= 1.0:
        return 0.0
    return -(p * math.log2(p) + (1.0 - p) * math.log2(1.0 - p))


def channel_capacity_bits(
    p_tp: float = eig.P_TRUE_POSITIVE, p_fp: float = eig.P_FALSE_POSITIVE
) -> float:
    """Information maximale, en bits, qu'une réponse oui/non peut transporter.

    Capacité du canal binaire (p_tp, p_fp) : le maximum, sur la masse ``m`` de
    l'attribut interrogé, de l'information mutuelle entre « la cible porte
    l'attribut » et « le joueur répond OUI ». Cherchée numériquement plutôt que
    par la forme fermée du canal asymétrique — le modèle en service est
    symétrique, et 4001 points sont exacts bien au-delà de la précision que
    cette borne revendique.

    Une capacité nulle (``p_tp == p_fp``) signifie que la réponse ne dépend pas
    de la question : aucune suite de questions ne conclut.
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
    """Tours minimaux pour lever ``n_items`` hypothèses équiprobables.

    Rend ``inf`` quand la partie ne peut pas converger : joueur qui ne répond
    jamais, ou modèle de réponse sans information.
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


def max_steps_for(n_items: int) -> int:
    """Budget de questions servi pour un vivier de ``n_items`` œuvres.

    Rend, pour les quatre viviers servis : **Easy 34, Normal 42, Hard 48,
    Impossible 52**. Ces valeurs sont le choix, la formule n'en est que le
    véhicule — elles sont épinglées par ``test_the_served_budgets``.
    """
    needed = minimum_turns(n_items, dont_know_rate=REFERENCE_DONT_KNOW_RATE)
    if not math.isfinite(needed):
        return FLOOR_MAX_STEPS
    return max(FLOOR_MAX_STEPS, round(needed * SAFETY_MARGIN))
