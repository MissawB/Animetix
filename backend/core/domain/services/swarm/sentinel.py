# -*- coding: utf-8 -*-
"""Façade du Minority Sentinel : le seul point d'entrée pour les appelants.

Assemble les quatre modules purs (`debate`, `decider`, `revision`, `journal`)
derrière une unique méthode `review()`. Le sentinel ne doit JAMAIS faire
échouer un consensus : toute panne interne (moteur, décideur, journal,
extraction) retombe sur le verdict d'origine, exactement le comportement
d'avant son introduction.
"""

import logging
import os
from dataclasses import dataclass
from enum import Enum
from typing import Any, Dict, Optional

from .debate import AgentVote, DebateFingerprint, DebateTrace, extract_fingerprint
from .decider import MARGIN_BAND, MARGIN_MIN, FlipDecider, RuleBasedDecider
from .journal import SentinelJournal
from .revision import run_revision_round

logger = logging.getLogger("animetix.swarm.sentinel")


class SentinelMode(str, Enum):
    """Trois postures : coupé, observateur silencieux, ou renversant."""

    OFF = "off"
    SHADOW = "shadow"
    ACTIVE = "active"


@dataclass(frozen=True)
class SentinelOutcome:
    """Résultat d'un examen : `triggered` dit si le tour 2 a eu lieu,
    `flipped` si le verdict a réellement été renversé (jamais en shadow).

    `would_flip` porte la DÉCISION du décideur, indépendamment du mode. C'est la
    seule façon de lire le mode `shadow` : `flipped` y vaut toujours False, donc
    lui seul ne distingue pas « le décideur a confirmé » de « le décideur voulait
    renverser, le mode l'en a empêché » — et c'est cette seconde information que
    le mode shadow existe pour produire. En `active`, les deux coïncident.
    """

    triggered: bool
    flipped: bool
    fingerprint: Optional[DebateFingerprint] = None
    # Défaut en dernière position : les replis construisent `SentinelOutcome`
    # avec deux arguments nommés, et aucun renversement n'y est jamais envisagé.
    would_flip: bool = False


def _mode_from_env() -> SentinelMode:
    """Lit `SWARM_SENTINEL_MODE`, par défaut `shadow`.

    Défaut révisé le 2026-08-06 (spec §8) : il valait `active`, mais le journal
    censé accumuler les données qui justifient les seuils (§7) écrit dans un
    chemin relatif au CWD — il n'écrit donc RIEN sur le système de fichiers en
    lecture seule de Cloud Run, l'exception étant avalée par conception. Mettre
    en production un composant qui renverse des verdicts facturés sans que les
    données censées valider sa règle s'accumulent était intenable. `shadow`
    calcule et trace sans jamais renverser ; le passage à `active` devient une
    décision prise sur des données.

    Une valeur inconnue ne doit PAS désactiver silencieusement le sentinel
    (une faute de frappe dans une config d'env ne doit pas couper l'observation
    sans qu'on s'en aperçoive) : on journalise et on retombe sur `shadow`.
    """
    raw = os.getenv("SWARM_SENTINEL_MODE", SentinelMode.SHADOW.value).strip().lower()
    try:
        return SentinelMode(raw)
    except ValueError:
        logger.warning("SWARM_SENTINEL_MODE='%s' inconnu : mode shadow conservé.", raw)
        return SentinelMode.SHADOW


class MinoritySentinel:
    """Point d'entrée unique : instancier puis appeler `review()`."""

    def __init__(
        self,
        engine: Optional[Any],
        decider: Optional[FlipDecider] = None,
        journal: Optional[SentinelJournal] = None,
        mode: Optional[SentinelMode] = None,
    ):
        self.engine = engine
        # `is None`, jamais `or` : un décideur/journal réel peut envelopper un
        # objet falsy (ex. un `Pipeline` scikit-learn vide a un `__len__` de 0)
        # et se ferait silencieusement remplacer par le défaut avec `or`.
        self.decider = decider if decider is not None else RuleBasedDecider()
        self.journal = journal if journal is not None else SentinelJournal()
        self.mode = mode if mode is not None else _mode_from_env()

    def review(
        self,
        *,
        fact: str,
        media: str,
        roles: Dict[str, str],
        votes: Dict[str, float],
        weights: Dict[str, float],
        consensus_score: float,
        threshold: float,
        accepted: bool,
    ) -> SentinelOutcome:
        """Examine un consensus. Ne lève jamais : en cas de pépin, le verdict
        d'origine tient, ce qui est exactement le comportement d'avant le
        sentinel."""
        if self.mode is SentinelMode.OFF:
            return SentinelOutcome(triggered=False, flipped=False)

        # Déclencheur UNILATÉRAL : seule une acceptation à marge fine peut être
        # renversée. Lancer un tour 2 sur un rejet ou une marge large reviendrait
        # à payer un appel LLM pour une décision impossible.
        margin = consensus_score - threshold
        if not (accepted and MARGIN_MIN <= margin <= MARGIN_BAND):
            return SentinelOutcome(triggered=False, flipped=False)

        try:
            revised = run_revision_round(
                self.engine,
                fact=fact,
                media=media,
                roles=roles,
                round1_votes=votes,
                consensus_score=consensus_score,
            )
            if revised is None:
                # Aucun signal de révision OBSERVÉ (moteur absent, en échec, ou
                # réponse inexploitable) : l'absence de signal n'est jamais un
                # signal. Renverser ici reviendrait à interpréter un timeout
                # comme « le dissident a tenu », exactement le bug corrigé le
                # 2026-08-06 (spec §5).
                logger.warning(
                    "Tour de révision sans signal exploitable : aucun "
                    "renversement possible, verdict d'origine conservé."
                )
                return SentinelOutcome(triggered=False, flipped=False)
            trace = DebateTrace(
                fact=fact,
                media=media,
                votes=tuple(
                    AgentVote(
                        agent=agent,
                        round1=vote,
                        # Un agent absent de la réponse du tour 2 garde son
                        # vote du tour 1 : silence n'est pas révision.
                        round2=revised.get(agent, vote),
                        weight=weights.get(agent, 0.0),
                        # Vrai seulement si l'agent figure RÉELLEMENT dans la
                        # réponse du tour 2 -- sinon `extract_fingerprint` ne
                        # doit jamais le compter comme un dissident constant.
                        revised=agent in revised,
                    )
                    for agent, vote in votes.items()
                ),
                consensus_score=consensus_score,
                threshold=threshold,
                accepted=accepted,
            )
            fingerprint = extract_fingerprint(trace)
            should_flip = bool(self.decider.should_flip(fingerprint))
            # En mode shadow, on observe et on journalise, mais on ne renverse
            # jamais réellement le verdict : c'est le but du mode.
            flipped = should_flip and self.mode is SentinelMode.ACTIVE
            self.journal.record(
                trace,
                fingerprint,
                flipped=flipped,
                would_flip=should_flip,
                mode=self.mode.value,
            )
            return SentinelOutcome(
                triggered=True,
                flipped=flipped,
                fingerprint=fingerprint,
                would_flip=should_flip,
            )
        except Exception as exc:
            logger.warning(
                "Sentinel indisponible (%s) : verdict d'origine conservé.", exc
            )
            return SentinelOutcome(triggered=False, flipped=False)
