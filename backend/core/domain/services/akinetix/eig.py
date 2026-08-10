"""Sélection de question par gain d'information attendu (EIG) exact.

L'espace d'hypothèses d'Akinetix est fini (catalogue + matrice d'attributs) :
le principe de BED-LLM (arXiv:2508.21184) — maximiser l'EIG sous le modèle
prédictif — se calcule ici en forme fermée, sans LLM, sous le même modèle de
vraisemblance bruité que la mise à jour du posterior. Comme la vraisemblance
ne dépend que de l'appartenance à l'attribut, l'EIG d'un attribut ne dépend
que de deux agrégats : la masse postérieure de ses membres et leur
contribution d'entropie partielle — d'où un scoring O(1) par attribut qui
permet d'évaluer tout le pool.
Spec : docs/specs/2026-08-06-akinetix-eig-selection-design.md
"""

import math
import random
from typing import Dict, List, Optional, Tuple

import numpy as np

# Modèle de bruit des réponses oui/non — unique source de vérité, partagée
# avec la table de vraisemblance de AkinetixEngine._update_classical_probs :
# le modèle qui sélectionne la question est le modèle qui met à jour.
P_TRUE_POSITIVE = 0.9
P_FALSE_POSITIVE = 0.1

# Un argmax pur poserait la même première question à chaque partie ; on tire
# uniformément parmi les attributs quasi-optimaux (>= band * EIG max).
VARIETY_BAND = 0.9


def total_entropy(probs: np.ndarray) -> float:
    """Entropie de Shannon du posterior (nats), termes nuls ignorés."""
    positive = probs[probs > 0]
    if positive.size == 0:
        return 0.0
    return float(-np.sum(positive * np.log(positive)))


def attribute_aggregates(
    probs: np.ndarray, attr_to_indices: Dict[str, List[int]]
) -> Dict[str, Tuple[float, float]]:
    """Pour chaque attribut : (masse postérieure, entropie partielle) de ses membres.

    L'entropie partielle est la contribution -sum(p*log p) des membres, pas
    l'entropie de la distribution renormalisée.
    """
    aggregates: Dict[str, Tuple[float, float]] = {}
    for attr, indices in attr_to_indices.items():
        member_probs = probs[indices]
        positive = member_probs[member_probs > 0]
        mass = float(member_probs.sum())
        h_partial = (
            float(-np.sum(positive * np.log(positive))) if positive.size else 0.0
        )
        aggregates[attr] = (mass, h_partial)
    return aggregates


def _posterior_entropy_part(
    likelihood: float, mass: float, h_partial: float, evidence: float
) -> float:
    """Contribution d'un groupe (membres ou non-membres) à H(posterior|réponse)."""
    if likelihood <= 0.0 or evidence <= 0.0:
        return 0.0
    ratio = likelihood / evidence
    return ratio * (h_partial - mass * math.log(ratio))


def expected_information_gain(
    mass: float,
    h_partial: float,
    h_total: float,
    p_tp: float = P_TRUE_POSITIVE,
    p_fp: float = P_FALSE_POSITIVE,
    p_answer: float = 1.0,
) -> float:
    """EIG exact d'une question binaire bruitée, en forme fermée.

    EIG = H(prior) - E_réponse[H(posterior | réponse)], avec
    P(oui|membre) = p_tp et P(oui|non-membre) = p_fp.

    ``p_answer`` est la probabilité que le joueur donne une réponse
    *informative*. Le moteur mappe « je ne sais pas » sur une vraisemblance
    0,5/0,5 : cette réponse laisse le posterior **inchangé**, donc son gain
    vaut exactement zéro. Avec une probabilité d'ignorance q indépendante de
    l'hypothèse, E[H(post)] = q·H + (1-q)·E_binaire[H(post)], d'où
    EIG = (1-q) · EIG_binaire — le facteur est exact, pas une approximation.

    **À savoir avant d'y toucher** : un ``p_answer`` identique pour tous les
    attributs multiplie tous les scores par la même constante et ne change
    **aucun** choix. Ce paramètre n'a d'effet que s'il **varie** d'un attribut
    à l'autre — typiquement par espace de noms (un joueur connaît le genre de
    son œuvre, rarement le studio). C'est aussi pourquoi l'EIG binaire reste
    exact tant que le style de réponse ne dépend pas de la question posée.
    """
    if not 0.0 <= p_answer <= 1.0:
        raise ValueError(f"p_answer hors [0,1] : {p_answer}")
    if p_answer == 0.0:
        return 0.0
    m = min(max(mass, 0.0), 1.0)
    h_in = max(h_partial, 0.0)
    h_out = max(h_total - h_in, 0.0)

    expected_posterior_entropy = 0.0
    for lik_member, lik_other in ((p_tp, p_fp), (1.0 - p_tp, 1.0 - p_fp)):
        evidence = lik_member * m + lik_other * (1.0 - m)
        if evidence <= 1e-12:
            continue
        h_post = _posterior_entropy_part(
            lik_member, m, h_in, evidence
        ) + _posterior_entropy_part(lik_other, 1.0 - m, h_out, evidence)
        expected_posterior_entropy += evidence * h_post

    return p_answer * max(h_total - expected_posterior_entropy, 0.0)


def select_question(
    scores: Dict[str, float],
    rng: random.Random,
    band: float = VARIETY_BAND,
) -> Optional[str]:
    """Tire un attribut parmi les quasi-optimaux (EIG >= band * max)."""
    if not scores:
        return None
    best = max(scores.values())
    if best <= 0.0:
        return rng.choice(sorted(scores))
    shortlist = sorted(a for a, s in scores.items() if s >= band * best)
    return rng.choice(shortlist)
