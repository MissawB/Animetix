"""Tests apparies : trancher un ecart de 1,5 point demande un test apparie.

Le banc joue chaque partie avec les DEUX politiques, sur la meme cible et la
meme graine d'oracle. Cet appariement est ce qui permet de comparer sur les
seules paires discordantes plutot que sur deux proportions independantes, dont
l'erreur type ecraserait l'ecart.

Toutes les fonctions refusent des sequences de longueurs differentes : un
appariement casse doit lever, pas produire un chiffre silencieux.
"""

import math
from typing import Dict, Sequence

from scipy import stats

Z_95 = 1.96


def _check_pairing(a: Sequence, b: Sequence) -> None:
    if len(a) != len(b):
        raise ValueError(f"series non appariees : {len(a)} vs {len(b)}")


def mcnemar_exact(a_wins: Sequence[bool], b_wins: Sequence[bool]) -> Dict:
    """McNemar exact sur les reussites appariees (A = reference, B = candidat).

    Version exacte et non l'approximation du chi2 : les discordances se
    comptent en dizaines, regime ou le chi2 n'est pas fiable.

    ``b10`` compte les parties gagnees par A seule, ``b01`` celles gagnees par
    B seule. Aucune discordance rend p = 1.0 : sans paire informative, il n'y a
    rien a rejeter.
    """
    _check_pairing(a_wins, b_wins)
    b10 = sum(1 for a, b in zip(a_wins, b_wins, strict=True) if a and not b)
    b01 = sum(1 for a, b in zip(a_wins, b_wins, strict=True) if b and not a)
    n_discordant = b10 + b01
    if n_discordant == 0:
        return {"b10": 0, "b01": 0, "n_discordant": 0, "p_value": 1.0}
    p_value = float(
        stats.binomtest(
            min(b10, b01), n_discordant, 0.5, alternative="two-sided"
        ).pvalue
    )
    return {
        "b10": b10,
        "b01": b01,
        "n_discordant": n_discordant,
        "p_value": p_value,
    }


def wilcoxon_signed(a_turns: Sequence[float], b_turns: Sequence[float]) -> Dict:
    """Wilcoxon signe sur les tours apparies.

    Non parametrique a dessein : la distribution du nombre de tours est
    tronquee au budget de la partie (`AkinetixGameState.max_steps`), donc ni
    normale ni symetrique.

    Des differences toutes nulles rendent p = 1.0 : scipy leve dans ce cas, et
    deux politiques identiques ne sont pas un resultat significatif.
    """
    _check_pairing(a_turns, b_turns)
    diffs = [a - b for a, b in zip(a_turns, b_turns, strict=True)]
    n_nonzero = sum(1 for d in diffs if d != 0)
    if n_nonzero == 0:
        return {"statistic": 0.0, "p_value": 1.0, "n_nonzero": 0}
    result = stats.wilcoxon(list(a_turns), list(b_turns), zero_method="wilcox")
    return {
        "statistic": float(result.statistic),
        "p_value": float(result.pvalue),
        "n_nonzero": n_nonzero,
    }


def paired_mean_diff_ci(
    a_turns: Sequence[float], b_turns: Sequence[float], z: float = Z_95
) -> Dict:
    """IC a 95 % de la difference APPARIEE de moyenne (a - b).

    L'erreur type porte sur les differences, pas sur les deux moyennes prises
    separement : c'est tout l'interet de l'appariement, et l'IC est d'autant
    plus etroit que les deux politiques rencontrent les memes cibles.
    """
    _check_pairing(a_turns, b_turns)
    n = len(a_turns)
    if n == 0:
        raise ValueError("series vides")
    diffs = [a - b for a, b in zip(a_turns, b_turns, strict=True)]
    mean = sum(diffs) / n
    if n < 2:
        return {"diff": mean, "lo": mean, "hi": mean, "stderr": 0.0}
    variance = sum((d - mean) ** 2 for d in diffs) / (n - 1)
    stderr = math.sqrt(variance / n)
    return {
        "diff": mean,
        "lo": mean - z * stderr,
        "hi": mean + z * stderr,
        "stderr": stderr,
    }
