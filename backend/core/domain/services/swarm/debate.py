# -*- coding: utf-8 -*-
"""Trace d'un débat d'essaim et empreinte qui s'en dérive.

Tout ce module est PUR : aucune I/O, aucun appel réseau, aucune horloge. C'est
ce qui permet de tester la logique de renversement sans moteur d'inférence.
"""

from dataclasses import dataclass
from typing import Tuple

# L'Avocat du Diable dissent PAR CONSTRUCTION (profil sceptique, base basse).
# Le compter comme minorité ferait sonner le sentinel à presque chaque consensus
# et détruirait la précision de renversement — la seule métrique qui compte
# (cf. arXiv:2606.29270). Son vote reste tracé, il n'est simplement pas éligible.
DEVILS_ADVOCATE = "Avocat du Diable"


@dataclass(frozen=True)
class AgentVote:
    agent: str
    round1: float
    round2: float
    weight: float
    # Vrai UNIQUEMENT si l'agent figure dans la réponse du tour 2. En dernière
    # position avec une valeur par défaut pour ne pas casser les appels
    # positionnels existants (Tâches 1 et 4). Corrige un bug de sûreté : sans ce
    # champ, un agent absent de la réponse (panne, timeout) retombe sur son vote
    # du tour 1, affiche un drift de zéro, et serait compté comme ayant « tenu »
    # sa position — alors qu'il n'a rien dit (cf. spec §5, corrigé 2026-08-06).
    revised: bool = False


@dataclass(frozen=True)
class DebateTrace:
    fact: str
    media: str
    votes: Tuple[AgentVote, ...]
    consensus_score: float
    threshold: float
    accepted: bool


@dataclass(frozen=True)
class DebateFingerprint:
    """Ce que le décideur observe. Descriptif seulement : aucun seuil ici."""

    margin: float
    accepted: bool
    minority_size: int
    minority_confidence: float
    minority_relevance: float
    revision_churn: float
    conformity: float
    top_dissent_relevance: float
    top_dissent_confidence: float
    top_dissent_drift: float


def _opposes(vote: float, threshold: float) -> bool:
    return vote < threshold


def extract_fingerprint(trace: DebateTrace) -> DebateFingerprint:
    eligible = [v for v in trace.votes if v.agent != DEVILS_ADVOCATE]

    # ATTENTION : `minority` (et donc `minority_size`/`minority_confidence`/
    # `minority_relevance` ci-dessous) ne filtre PAS sur `revised`. Un agent
    # absent du tour 2 y compte avec son `round2` replié sur son vote du tour
    # 1. `RuleBasedDecider` ne lit pas ces trois champs, donc c'est inerte
    # aujourd'hui -- mais un décideur entraîné qui les consommerait bruts
    # réintroduirait « le silence vaut signal » (spec §5).
    minority = [v for v in eligible if _opposes(v.round2, trace.threshold)]
    minority_confidence = (
        sum(1.0 - v.round2 for v in minority) / len(minority) if minority else 0.0
    )
    minority_relevance = (
        sum(v.weight for v in minority) / len(minority) if minority else 0.0
    )

    changed = [v for v in trace.votes if v.round1 != v.round2]
    revision_churn = len(changed) / len(trace.votes) if trace.votes else 0.0

    # Conformité : parmi ceux qui s'opposaient au tour 1, combien se sont ralliés ?
    # C'est le signal de sycophancie : un dissident qui cède après avoir vu le
    # décompte n'apporte aucune information.
    opposed_r1 = [v for v in eligible if _opposes(v.round1, trace.threshold)]
    conformed = [v for v in opposed_r1 if not _opposes(v.round2, trace.threshold)]
    conformity = len(conformed) / len(opposed_r1) if opposed_r1 else 0.0

    # Le « meilleur » dissident : le plus pertinent parmi ceux qui ont tenu aux
    # DEUX tours. Un agent qui n'était pas opposé au tour 1 n'a rien « tenu ».
    # `revised` est une troisième condition, pas une formalité : sans elle, un
    # agent absent de la réponse du tour 2 (round2 replié sur round1, drift nul)
    # serait compté comme ayant tenu alors qu'il n'a jamais reparlé.
    held = [v for v in minority if v.revised and _opposes(v.round1, trace.threshold)]
    top = max(held, key=lambda v: (v.weight, 1.0 - v.round2), default=None)

    return DebateFingerprint(
        margin=round(trace.consensus_score - trace.threshold, 6),
        accepted=trace.accepted,
        minority_size=len(minority),
        minority_confidence=round(minority_confidence, 6),
        minority_relevance=round(minority_relevance, 6),
        revision_churn=round(revision_churn, 6),
        conformity=round(conformity, 6),
        top_dissent_relevance=round(top.weight, 6) if top else 0.0,
        top_dissent_confidence=round(1.0 - top.round2, 6) if top else 0.0,
        # Érosion de la conviction entre les deux tours, jamais négative :
        # se renforcer n'est pas un affaiblissement.
        top_dissent_drift=round(max(0.0, top.round2 - top.round1), 6) if top else 0.0,
    )
