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

Le tiebreak CFR de l'ancienne version n'est reproduit dans aucun bras : ses
utilites etaient un hash de longueur de chaine, donc du bruit, et on ne veut
pas mesurer le retrait d'un bruit.
"""

from typing import Callable, Dict, List, Optional

import numpy as np

LEGACY_ATTRIBUTE_CAP = 200

# Politiques que le banc sait construire. `eig` n'apparait pas : c'est le
# comportement natif du moteur, rien n'est substitue.
SUBSTITUTED_POLICIES = ("legacy", "full")
ALL_POLICIES = ("legacy", "full", "eig")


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


def make_policy(engine, policy: str) -> Callable:
    """Politique substituable a ``engine._propose_classical_question``.

    Les noms de parametres reprennent ceux de la vraie methode : le moteur
    l'appelle par mot-cle a certains endroits.
    """
    if policy not in SUBSTITUTED_POLICIES:
        raise ValueError(
            f"politique non substituable : {policy!r} (attendu {SUBSTITUTED_POLICIES})"
        )
    cap = LEGACY_ATTRIBUTE_CAP if policy == "legacy" else None

    def _policy(items, attributes, probs, asked_attrs, fine_attributes=None):
        return balanced_propose(
            engine, items, attributes, probs, asked_attrs, fine_attributes, cap=cap
        )

    return _policy
