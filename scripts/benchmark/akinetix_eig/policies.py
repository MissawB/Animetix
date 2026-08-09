"""Copie figee de l'heuristique remplacee, pour avoir un terme de comparaison.

L'ancienne politique scorait l'equilibre du partage (``1 - |p_oui - 0.5| * 2``)
sur les 200 PREMIERS attributs seulement, puis departageait par un solveur CFR
dont les utilites etaient un hash de longueur de chaine -- donc du bruit. Le
tiebreak n'est pas reproduit ici : ce qu'on veut mesurer, c'est l'apport de
l'EIG sur le critere lui-meme, pas celui du retrait d'un bruit.

Le point important est la TRONCATURE a 200 : sur le catalogue reel, une tranche
Normal expose environ 500 attributs, donc l'ancienne politique en ignorait la
majorite -- c'est une part de l'ecart attendu, et elle doit rester visible.
"""

from typing import Callable, Dict, List, Optional

import numpy as np

LEGACY_ATTRIBUTE_CAP = 200


def legacy_propose(
    engine,
    items: List[Dict],
    attributes: List[str],
    probs: np.ndarray,
    asked_attrs: set,
    fine_attributes: Optional[Dict] = None,
) -> Optional[str]:
    """Heuristique split-balance tronquee, telle qu'elle etait servie."""
    candidates = [a for a in attributes if a not in asked_attrs]
    if not candidates or probs.size == 0:
        return None

    considered = candidates[:LEGACY_ATTRIBUTE_CAP]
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


def make_legacy_policy(engine) -> Callable:
    """Politique substituable a ``engine._propose_classical_question``.

    Les noms de parametres reprennent ceux de la vraie methode : le moteur
    l'appelle par mot-cle a certains endroits.
    """

    def _policy(items, attributes, probs, asked_attrs, fine_attributes=None):
        return legacy_propose(
            engine, items, attributes, probs, asked_attrs, fine_attributes
        )

    return _policy
