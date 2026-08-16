"""Politiques de question comparees par le banc.

Trois bras, et le troisieme existe pour une raison precise : l'ancienne
heuristique cumulait DEUX defauts -- un critere (equilibre du partage) et une
TRONCATURE aux 200 premiers attributs, alors que le pool reel en compte 347 a
Easy et 688 a Impossible. Comparer l'EIG a elle seule confond les deux, et
attribuerait au critere d'information un gain qui vient peut-etre du simple
fait de regarder tout le pool.

- ``legacy`` : equilibre du partage, tronque a 200. Ce qui etait servi.
- ``full``   : le MEME critere, sans troncature. Le temoin qui separe les deux.
- ``eig``    : la politique en service (implementee dans le moteur).
- ``known``  : l'EIG pondere par la probabilite que le joueur REPONDE, espace
  de noms par espace de noms. Candidate, pas servie.

Le tiebreak CFR de l'ancienne version n'est reproduit dans aucun bras : ses
utilites etaient un hash de longueur de chaine, donc du bruit, et on ne veut
pas mesurer le retrait d'un bruit.
"""

from typing import Callable, Dict, List, Optional

import numpy as np
from core.domain.services.akinetix import eig

LEGACY_ATTRIBUTE_CAP = 200

# Politiques que le banc sait construire. `eig` n'apparait pas : c'est le
# comportement natif du moteur, rien n'est substitue.
SUBSTITUTED_POLICIES = ("legacy", "full", "known")
ALL_POLICIES = ("legacy", "full", "eig", "known")

# Probabilite qu'un joueur reponde a une question de cet espace de noms.
#
# CES VALEURS SONT DECLAREES, PAS MESUREES. Elles encodent un jugement -- on
# connait le genre de l'oeuvre a laquelle on pense, rarement son studio -- et
# la telemetrie posee le 2026-08-10 (`history[].attr`) est le seul chemin vers
# des taux observes. Avec deux parties enregistrees en deux mois, il n'y aura
# rien a en tirer avant longtemps. Tout resultat obtenu avec cette grille se
# lit donc comme conditionnel a elle, et c'est pourquoi le banc mesure aussi le
# cas MAL SPECIFIE, ou la grille du moteur differe de celle du joueur.
DEFAULT_ANSWER_RATES: Dict[str, float] = {
    "format": 0.98,  # serie ou film : on ne s'y trompe pas
    "genre": 0.97,
    "platform": 0.90,  # pour un jeu, la machine est memorable
    "era": 0.85,  # l'annee a la tranche pres
    "fine": 0.85,  # traits de personnage : ce dont on se souvient le mieux
    "theme": 0.75,
    "origin": 0.70,  # « adaptee d'un manga ? » -- souvent su, pas toujours
    "tag": 0.70,  # les tags AniList descendent tres fin
    "length": 0.65,  # le nombre d'episodes, meme en tranches, s'oublie
    "studio": 0.35,  # le point noir : personne ne cite son studio
}


def balanced_propose(
    engine,
    items: List[Dict],
    attributes: List[str],
    probs: np.ndarray,
    asked_attrs: set,
    fine_attributes: Optional[Dict] = None,
    cap: Optional[int] = LEGACY_ATTRIBUTE_CAP,
) -> Optional[str]:
    """Equilibre du partage : ``1 - |p_oui - 0.5| * 2``, maximise.

    ``cap=None`` score tout le pool ; ``cap=200`` reproduit ce qui etait servi.
    """
    candidates = [a for a in attributes if a not in asked_attrs]
    if not candidates or probs.size == 0:
        return None

    considered = candidates if cap is None else candidates[:cap]
    considered_set = set(considered)
    attr_to_indices: Dict[str, List[int]] = {}
    for index, item in enumerate(items):
        for attr in engine._item_attribute_set(item, fine_attributes or {}):
            if attr in considered_set:
                attr_to_indices.setdefault(attr, []).append(index)

    best_attr, best_score = None, -1.0
    for attr in considered:
        indices = attr_to_indices.get(attr)
        p_yes = float(probs[indices].sum()) if indices else 0.0
        score = 1.0 - abs(p_yes - 0.5) * 2
        if score > best_score:
            best_attr, best_score = attr, score
    return best_attr


def known_propose(
    engine,
    items: List[Dict],
    attributes: List[str],
    probs: np.ndarray,
    asked_attrs: set,
    answer_rates: Optional[Dict[str, float]] = None,
    fine_attributes: Optional[Dict] = None,
) -> Optional[str]:
    """EIG pondere par la probabilite que le joueur reponde.

    Identique a ``_propose_classical_question`` du moteur, a un facteur pres :
    chaque score est multiplie par le taux de reponse de son espace de noms.
    Ce facteur est EXACT et non une heuristique -- « je ne sais pas » laisse le
    posterior inchange, donc son gain vaut zero et
    ``EIG = (1-q) * EIG_binaire``.

    Un espace de noms absent de la grille garde son poids plein : la grille
    declare ce qu'on croit savoir, elle ne penalise pas ce qu'elle ignore.
    """
    candidates = [a for a in attributes if a not in asked_attrs]
    if not candidates or probs.size == 0:
        return None

    rates = DEFAULT_ANSWER_RATES if answer_rates is None else answer_rates
    candidate_set = set(candidates)
    attr_to_indices: Dict[str, List[int]] = {}
    for index, item in enumerate(items):
        for attr in engine._item_attribute_set(item, fine_attributes or {}):
            if attr in candidate_set:
                attr_to_indices.setdefault(attr, []).append(index)

    h_total = eig.total_entropy(probs)
    aggregates = eig.attribute_aggregates(probs, attr_to_indices)
    scores = {
        attr: eig.expected_information_gain(
            mass,
            h_partial,
            h_total,
            p_answer=rates.get(attr.partition(":")[0], 1.0),
        )
        for attr, (mass, h_partial) in aggregates.items()
    }
    return eig.select_question(scores, engine._rng) or candidates[0]


def make_policy(engine, policy: str) -> Callable:
    """Politique substituable a ``engine._propose_classical_question``.

    Les noms de parametres reprennent ceux de la vraie methode : le moteur
    l'appelle par mot-cle a certains endroits.
    """
    if policy not in SUBSTITUTED_POLICIES:
        raise ValueError(
            f"politique non substituable : {policy!r} (attendu {SUBSTITUTED_POLICIES})"
        )

    if policy == "known":

        def _known(items, attributes, probs, asked_attrs, fine_attributes=None):
            return known_propose(
                engine,
                items,
                attributes,
                probs,
                asked_attrs,
                fine_attributes=fine_attributes,
            )

        return _known

    cap = LEGACY_ATTRIBUTE_CAP if policy == "legacy" else None

    def _policy(items, attributes, probs, asked_attrs, fine_attributes=None):
        return balanced_propose(
            engine, items, attributes, probs, asked_attrs, fine_attributes, cap=cap
        )

    return _policy
