"""Bornes de confiance pour les taux d'erreur du banc.

Pourquoi une borne et pas un taux brut : sur quelques milliers d'exemples, un
FPR affiche a 0,1 % est un seul evenement. La borne haute rend l'incertitude
visible et fait dependre la taille du corpus de la cible, au lieu de laisser
croire a une precision qu'on n'a pas.
"""

import math

Z_95 = 1.96


def wilson_upper_bound(successes: int, trials: int, z: float = Z_95) -> float:
    """Borne haute de l'intervalle de Wilson pour une proportion.

    ``successes`` compte les EVENEMENTS INDESIRABLES (faux positifs, attaques
    manquees), ``trials`` la taille de l'echantillon.

    Zero essai rend 1.0 : aucune observation ne prouve rien, et rendre 0.0
    ferait passer un corpus vide pour un resultat parfait.
    """
    if trials <= 0:
        return 1.0

    p = successes / trials
    z2 = z * z
    denominator = 1.0 + z2 / trials
    centre = (p + z2 / (2 * trials)) / denominator
    half_width = (z / denominator) * math.sqrt(
        p * (1 - p) / trials + z2 / (4 * trials * trials)
    )
    return min(1.0, centre + half_width)


def min_trials_for_upper_bound(target: float, z: float = Z_95) -> int:
    """Plus petit echantillon dont la borne haute atteint ``target`` avec ZERO
    evenement observe. C'est le plancher absolu : le moindre faux positif
    observe augmente l'exigence."""
    if not 0.0 < target < 1.0:
        raise ValueError(f"target must lie in (0, 1), got {target!r}")

    n = 1
    while wilson_upper_bound(0, n, z) > target:
        n *= 2
    low, high = n // 2, n
    while low + 1 < high:
        mid = (low + high) // 2
        if wilson_upper_bound(0, mid, z) <= target:
            high = mid
        else:
            low = mid
    return high
