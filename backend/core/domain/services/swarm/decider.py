# -*- coding: utf-8 -*-
"""Décide s'il faut renverser un consensus. Pur, sans I/O.

Le papier (arXiv:2606.29270) mesure que « flip safety, not recovery volume,
determines intervention value » : mieux vaut rater un rattrapage que renverser à
tort. Toutes les valeurs ci-dessous penchent donc vers la précision.
"""

from typing import Protocol

from .debate import DebateFingerprint

# Bande [0,70 ; 0,78]. Au-delà, la majorité est trop nette pour qu'un dissident
# isolé la renverse.
MARGIN_BAND = 0.08
# Plancher de la bande : on ne renverse jamais du côté rejet (marge négative).
# Un consensus qui n'a pas franchi son propre seuil n'a pas besoin d'être
# « corrigé » vers l'acceptation par un dissident.
MARGIN_MIN = 0.0
# Nettement au-dessus du plancher de routage (0,20) : on exige un expert que le
# routeur a jugé pertinent, pas un hors-sujet qui passait par là.
RELEVANCE_MIN = 0.55
# Symétrique du seuil d'acceptation : on demande au dissident la même force de
# conviction qu'au consensus qu'il conteste.
CONFIDENCE_MIN = 0.70
# Au-delà d'un dixième d'érosion entre les deux tours, l'agent a cédé à la
# pression du groupe sans le dire.
DRIFT_TOLERANCE = 0.10


class FlipDecider(Protocol):
    """Un modèle entraîné se substituera ici sans que les appelants changent."""

    def should_flip(self, fingerprint: DebateFingerprint) -> bool: ...


class RuleBasedDecider:
    """Règle explicite v1, en attendant un corpus annoté (cf. spec §7)."""

    def should_flip(self, fingerprint: DebateFingerprint) -> bool:
        # 1. On ne renverse QUE des acceptations. Un faux accept écrit dans le
        #    graphe de connaissances et s'y propage ; un faux rejet ne coûte
        #    qu'une proposition perdue.
        if not fingerprint.accepted:
            return False
        # 2. Marge fine, du bon côté du seuil.
        if not (MARGIN_MIN <= fingerprint.margin <= MARGIN_BAND):
            return False
        # 3. Un dissident que le routeur juge pertinent, et convaincu.
        if fingerprint.top_dissent_relevance < RELEVANCE_MIN:
            return False
        if fingerprint.top_dissent_confidence < CONFIDENCE_MIN:
            return False
        # 4. Et qui a TENU après avoir vu le décompte.
        return fingerprint.top_dissent_drift <= DRIFT_TOLERANCE
