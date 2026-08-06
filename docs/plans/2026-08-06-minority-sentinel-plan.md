# Minority Sentinel Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Renverser un consensus d'essaim accepté de justesse quand un expert pertinent du domaine s'y oppose et tient sa position après avoir vu le décompte.

**Architecture:** Un package `backend/core/domain/services/swarm/` qui n'est appelé qu'à un seul endroit — la fin de `SwarmConsensusOrchestrator.get_paxos_diagnostics()`. Les données (trace de débat) et la dérivation (empreinte) sont des structures et fonctions **pures**, testables sans moteur ni réseau ; seuls le tour de révision (appel LLM) et le journal (écriture fichier) touchent le monde extérieur. La décision de renversement est derrière un `Protocol` pour qu'un modèle entraîné remplace la règle plus tard sans toucher aux appelants.

**Tech Stack:** Python 3.12, Pydantic v2 (déjà utilisé pour les sorties structurées du moteur), pytest. **Aucune nouvelle dépendance.**

## Global Constraints

- **Spec de référence :** `docs/specs/2026-08-06-minority-sentinel-design.md`. En cas de doute, le spec tranche.
- **Worktree :** `.claude/worktrees/minority-sentinel`, branche `worktree-minority-sentinel`. Tous les chemins de ce plan sont relatifs à la racine du worktree.
- **Lancer les tests** avec le venv de main, sans réinstaller : `"../../../.venv/Scripts/python.exe" -m pytest <chemin> -v`
- **Aucune nouvelle dépendance.** `scikit-learn` est déjà présent mais n'est **pas** utilisé dans cette v1.
- **`swarm/` est un package d'espace de noms : PAS de `__init__.py`** — c'est la convention du dépôt (`backend/core/domain/services/neuro_symbolic/` n'en a pas et s'importe en relatif).
- **Ne jamais modifier `propose_fact()`** — code mort (aucun appelant en production).
- **Le sentinel ne peut jamais casser le consensus.** Toute exception est capturée et laisse le verdict d'origine.
- **Style :** docstrings et commentaires en français, comme le reste de `backend/core/domain/services/`. Les commentaires expliquent *pourquoi*, pas *quoi*.
- **Seuils :** constantes nommées en tête de `decider.py`, jamais des littéraux dans les conditions.

---

### Task 1: Trace de débat et empreinte (pur, sans I/O)

**Files:**
- Create: `backend/core/domain/services/swarm/debate.py`
- Test: `tests/core/services/test_swarm_debate.py`

**Interfaces:**
- Consumes: rien (première tâche).
- Produces: `AgentVote(agent: str, round1: float, round2: float, weight: float, revised: bool = False)` — le champ `revised` a été ajouté après la revue (cf. spec §5), `DebateTrace(fact, media, votes: tuple[AgentVote, ...], consensus_score: float, threshold: float, accepted: bool)`, `DebateFingerprint` (10 champs, voir code), `extract_fingerprint(trace: DebateTrace) -> DebateFingerprint`, et la constante `DEVILS_ADVOCATE = "Avocat du Diable"`.

- [ ] **Step 1: Écrire les tests qui échouent**

```python
# tests/core/services/test_swarm_debate.py
import pytest


def _trace(votes, *, score=0.74, accepted=True):
    from core.domain.services.swarm.debate import AgentVote, DebateTrace

    return DebateTrace(
        fact="Luffy possède le Gomu Gomu no Mi.",
        media="One Piece",
        votes=tuple(AgentVote(*v) for v in votes),
        consensus_score=score,
        threshold=0.70,
        accepted=accepted,
    )


def test_marge_est_signee_par_rapport_au_seuil():
    from core.domain.services.swarm.debate import extract_fingerprint

    fp = extract_fingerprint(_trace([("Expert Lore", 0.9, 0.9, 0.8)], score=0.74))
    assert fp.margin == pytest.approx(0.04)
    assert fp.accepted is True


def test_aucun_opposant_donne_une_minorite_vide():
    from core.domain.services.swarm.debate import extract_fingerprint

    fp = extract_fingerprint(
        _trace([("Expert Lore", 0.9, 0.9, 0.8), ("Expert Visuel", 0.8, 0.8, 0.5)])
    )
    assert fp.minority_size == 0
    assert fp.top_dissent_relevance == 0.0
    assert fp.top_dissent_confidence == 0.0


def test_opposant_compte_et_sa_confiance_est_l_inverse_du_vote():
    from core.domain.services.swarm.debate import extract_fingerprint

    fp = extract_fingerprint(
        _trace([("Expert Lore", 0.2, 0.2, 0.9), ("Expert Visuel", 0.9, 0.9, 0.4)])
    )
    assert fp.minority_size == 1
    assert fp.minority_confidence == pytest.approx(0.8)
    assert fp.minority_relevance == pytest.approx(0.9)


def test_avocat_du_diable_n_est_jamais_compte_comme_minorite():
    from core.domain.services.swarm.debate import extract_fingerprint

    fp = extract_fingerprint(
        _trace([("Avocat du Diable", 0.05, 0.05, 0.9), ("Expert Lore", 0.9, 0.9, 0.8)])
    )
    assert fp.minority_size == 0
    assert fp.top_dissent_relevance == 0.0


def test_le_meilleur_dissident_est_le_plus_pertinent():
    from core.domain.services.swarm.debate import extract_fingerprint

    fp = extract_fingerprint(
        _trace(
            [
                ("Expert Visuel", 0.3, 0.3, 0.35),
                ("Expert Lore", 0.1, 0.1, 0.95),
            ]
        )
    )
    assert fp.top_dissent_relevance == pytest.approx(0.95)
    assert fp.top_dissent_confidence == pytest.approx(0.9)
    assert fp.top_dissent_drift == pytest.approx(0.0)


def test_dissident_qui_s_erode_a_un_drift_positif():
    from core.domain.services.swarm.debate import extract_fingerprint

    fp = extract_fingerprint(_trace([("Expert Lore", 0.10, 0.35, 0.9)]))
    assert fp.top_dissent_drift == pytest.approx(0.25)


def test_dissident_qui_se_rallie_ne_tient_plus_donc_disparait():
    from core.domain.services.swarm.debate import extract_fingerprint

    fp = extract_fingerprint(
        _trace([("Expert Lore", 0.2, 0.95, 0.9), ("Expert Visuel", 0.9, 0.9, 0.4)])
    )
    assert fp.top_dissent_relevance == 0.0
    assert fp.conformity == pytest.approx(1.0)


def test_churn_et_conformite():
    from core.domain.services.swarm.debate import extract_fingerprint

    fp = extract_fingerprint(
        _trace(
            [
                ("Expert Lore", 0.2, 0.95, 0.9),
                ("Expert Visuel", 0.3, 0.3, 0.5),
                ("Historien Otaku", 0.9, 0.9, 0.6),
            ]
        )
    )
    assert fp.revision_churn == pytest.approx(1 / 3)
    assert fp.conformity == pytest.approx(0.5)


def test_trace_sans_vote_ne_leve_pas():
    from core.domain.services.swarm.debate import extract_fingerprint

    fp = extract_fingerprint(_trace([]))
    assert fp.minority_size == 0
    assert fp.revision_churn == 0.0
    assert fp.conformity == 0.0
```

- [ ] **Step 2: Lancer les tests pour vérifier qu'ils échouent**

Run: `"../../../.venv/Scripts/python.exe" -m pytest tests/core/services/test_swarm_debate.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'core.domain.services.swarm'`

- [ ] **Step 3: Écrire l'implémentation minimale**

```python
# backend/core/domain/services/swarm/debate.py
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
    held = [v for v in minority if _opposes(v.round1, trace.threshold)]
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
```

- [ ] **Step 4: Lancer les tests pour vérifier qu'ils passent**

Run: `"../../../.venv/Scripts/python.exe" -m pytest tests/core/services/test_swarm_debate.py -v`
Expected: PASS (9 tests)

- [ ] **Step 5: Commit**

```bash
git add backend/core/domain/services/swarm/debate.py tests/core/services/test_swarm_debate.py
git commit -m "feat(swarm): trace de debat et empreinte, l'Avocat du Diable hors minorite"
```

---

### Task 2: Le décideur et ses seuils

**Files:**
- Create: `backend/core/domain/services/swarm/decider.py`
- Test: `tests/core/services/test_swarm_decider.py`

**Interfaces:**
- Consumes: `DebateFingerprint` de Task 1.
- Produces: `FlipDecider` (Protocol, méthode `should_flip(fingerprint: DebateFingerprint) -> bool`), `RuleBasedDecider`, et les constantes `MARGIN_BAND = 0.08`, `RELEVANCE_MIN = 0.55`, `CONFIDENCE_MIN = 0.70`, `DRIFT_TOLERANCE = 0.10`.

- [ ] **Step 1: Écrire les tests qui échouent**

```python
# tests/core/services/test_swarm_decider.py
import pytest


def _fp(**overrides):
    """Une empreinte qui satisfait TOUTES les clauses ; chaque test en casse une."""
    from core.domain.services.swarm.debate import DebateFingerprint

    base = dict(
        margin=0.04,
        accepted=True,
        minority_size=1,
        minority_confidence=0.8,
        minority_relevance=0.9,
        revision_churn=0.0,
        conformity=0.0,
        top_dissent_relevance=0.9,
        top_dissent_confidence=0.85,
        top_dissent_drift=0.0,
    )
    base.update(overrides)
    return DebateFingerprint(**base)


def test_le_cas_nominal_renverse():
    from core.domain.services.swarm.decider import RuleBasedDecider

    assert RuleBasedDecider().should_flip(_fp()) is True


def test_un_rejet_n_est_jamais_renverse():
    from core.domain.services.swarm.decider import RuleBasedDecider

    assert RuleBasedDecider().should_flip(_fp(accepted=False, margin=-0.04)) is False


def test_marge_trop_large_ne_renverse_pas():
    from core.domain.services.swarm.decider import RuleBasedDecider

    assert RuleBasedDecider().should_flip(_fp(margin=0.20)) is False


def test_marge_negative_sur_un_accepte_ne_renverse_pas():
    from core.domain.services.swarm.decider import RuleBasedDecider

    assert RuleBasedDecider().should_flip(_fp(margin=-0.01)) is False


def test_dissident_hors_sujet_ne_renverse_pas():
    from core.domain.services.swarm.decider import RuleBasedDecider

    assert RuleBasedDecider().should_flip(_fp(top_dissent_relevance=0.30)) is False


def test_dissident_peu_convaincu_ne_renverse_pas():
    from core.domain.services.swarm.decider import RuleBasedDecider

    assert RuleBasedDecider().should_flip(_fp(top_dissent_confidence=0.55)) is False


def test_dissident_qui_s_erode_ne_renverse_pas():
    from core.domain.services.swarm.decider import RuleBasedDecider

    assert RuleBasedDecider().should_flip(_fp(top_dissent_drift=0.25)) is False


def test_absence_de_dissident_ne_renverse_pas():
    from core.domain.services.swarm.decider import RuleBasedDecider

    fp = _fp(
        minority_size=0,
        top_dissent_relevance=0.0,
        top_dissent_confidence=0.0,
    )
    assert RuleBasedDecider().should_flip(fp) is False


@pytest.mark.parametrize("margin", [0.0, 0.08])
def test_les_bornes_de_la_bande_sont_inclusives(margin):
    from core.domain.services.swarm.decider import RuleBasedDecider

    assert RuleBasedDecider().should_flip(_fp(margin=margin)) is True
```

- [ ] **Step 2: Lancer les tests pour vérifier qu'ils échouent**

Run: `"../../../.venv/Scripts/python.exe" -m pytest tests/core/services/test_swarm_decider.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'core.domain.services.swarm.decider'`

- [ ] **Step 3: Écrire l'implémentation minimale**

```python
# backend/core/domain/services/swarm/decider.py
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
        if not (0.0 <= fingerprint.margin <= MARGIN_BAND):
            return False
        # 3. Un dissident que le routeur juge pertinent, et convaincu.
        if fingerprint.top_dissent_relevance < RELEVANCE_MIN:
            return False
        if fingerprint.top_dissent_confidence < CONFIDENCE_MIN:
            return False
        # 4. Et qui a TENU après avoir vu le décompte.
        return fingerprint.top_dissent_drift <= DRIFT_TOLERANCE
```

- [ ] **Step 4: Lancer les tests pour vérifier qu'ils passent**

Run: `"../../../.venv/Scripts/python.exe" -m pytest tests/core/services/test_swarm_decider.py -v`
Expected: PASS (10 tests)

- [ ] **Step 5: Commit**

```bash
git add backend/core/domain/services/swarm/decider.py tests/core/services/test_swarm_decider.py
git commit -m "feat(swarm): regle de renversement biaisee haute-precision"
```

---

### Task 3: Le tour de révision

**Files:**
- Create: `backend/core/domain/services/swarm/revision.py`
- Test: `tests/core/services/test_swarm_revision.py`

**Interfaces:**
- Consumes: rien de Task 1/2 (module indépendant).
- Produces: `SwarmRevisionVotes` (BaseModel, champ `votes: Dict[str, float]`) et `run_revision_round(engine, *, fact, media, roles, round1_votes, consensus_score) -> Dict[str, float]`. Renvoie `{}` sur toute défaillance — l'appelant retombe alors sur les votes du tour 1.

- [ ] **Step 1: Écrire les tests qui échouent**

```python
# tests/core/services/test_swarm_revision.py
from unittest.mock import MagicMock


ROLES = {"Expert Lore": "véracité du lore", "Expert Visuel": "cohérence visuelle"}
R1 = {"Expert Lore": 0.2, "Expert Visuel": 0.9}


def test_les_votes_revises_sont_rendus():
    from core.domain.services.swarm.revision import (
        SwarmRevisionVotes,
        run_revision_round,
    )

    engine = MagicMock()
    engine.generate_structured.return_value = SwarmRevisionVotes(
        votes={"Expert Lore": 0.15, "Expert Visuel": 0.88}
    )

    result = run_revision_round(
        engine,
        fact="Un fait",
        media="Une œuvre",
        roles=ROLES,
        round1_votes=R1,
        consensus_score=0.74,
    )

    assert result == {"Expert Lore": 0.15, "Expert Visuel": 0.88}


def test_le_prompt_expose_le_decompte_et_le_vote_de_chacun():
    from core.domain.services.swarm.revision import (
        SwarmRevisionVotes,
        run_revision_round,
    )

    engine = MagicMock()
    engine.generate_structured.return_value = SwarmRevisionVotes(votes={})

    run_revision_round(
        engine,
        fact="Un fait",
        media="Une œuvre",
        roles=ROLES,
        round1_votes=R1,
        consensus_score=0.74,
    )

    prompt = engine.generate_structured.call_args.kwargs["prompt"]
    assert "0.74" in prompt
    assert "Expert Lore" in prompt
    assert "0.2" in prompt


def test_un_moteur_en_echec_rend_un_dict_vide():
    from core.domain.services.swarm.revision import run_revision_round

    engine = MagicMock()
    engine.generate_structured.side_effect = RuntimeError("brain injoignable")

    assert (
        run_revision_round(
            engine,
            fact="f",
            media="m",
            roles=ROLES,
            round1_votes=R1,
            consensus_score=0.74,
        )
        == {}
    )


def test_une_reponse_illisible_rend_un_dict_vide():
    from core.domain.services.swarm.revision import run_revision_round

    engine = MagicMock()
    engine.generate_structured.return_value = "pas un modele"

    assert (
        run_revision_round(
            engine,
            fact="f",
            media="m",
            roles=ROLES,
            round1_votes=R1,
            consensus_score=0.74,
        )
        == {}
    )


def test_un_dict_brut_est_accepte():
    from core.domain.services.swarm.revision import run_revision_round

    engine = MagicMock()
    engine.generate_structured.return_value = {"votes": {"Expert Lore": 0.3}}

    result = run_revision_round(
        engine,
        fact="f",
        media="m",
        roles=ROLES,
        round1_votes=R1,
        consensus_score=0.74,
    )
    assert result == {"Expert Lore": 0.3}


def test_les_votes_hors_bornes_sont_ignores():
    from core.domain.services.swarm.revision import (
        SwarmRevisionVotes,
        run_revision_round,
    )

    engine = MagicMock()
    engine.generate_structured.return_value = SwarmRevisionVotes(
        votes={"Expert Lore": 1.8, "Expert Visuel": 0.5}
    )

    result = run_revision_round(
        engine,
        fact="f",
        media="m",
        roles=ROLES,
        round1_votes=R1,
        consensus_score=0.74,
    )
    assert result == {"Expert Visuel": 0.5}


def test_sans_moteur_rend_un_dict_vide():
    from core.domain.services.swarm.revision import run_revision_round

    assert (
        run_revision_round(
            None,
            fact="f",
            media="m",
            roles=ROLES,
            round1_votes=R1,
            consensus_score=0.74,
        )
        == {}
    )
```

- [ ] **Step 2: Lancer les tests pour vérifier qu'ils échouent**

Run: `"../../../.venv/Scripts/python.exe" -m pytest tests/core/services/test_swarm_revision.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'core.domain.services.swarm.revision'`

- [ ] **Step 3: Écrire l'implémentation minimale**

```python
# backend/core/domain/services/swarm/revision.py
# -*- coding: utf-8 -*-
"""Second tour : les agents voient le décompte et révisent, ou tiennent.

C'est ce tour qui produit le signal que le papier exploite — sans révision, on
ne peut pas distinguer un dissident convaincu d'un dissident qui aurait cédé.
"""

import logging
from typing import Any, Dict, Optional

from pydantic import BaseModel, Field

logger = logging.getLogger("animetix.swarm.sentinel")


class SwarmRevisionVotes(BaseModel):
    votes: Dict[str, float] = Field(
        ...,
        description="Vote révisé (0.0-1.0) de chaque expert après avoir vu le décompte.",
    )


def run_revision_round(
    engine: Optional[Any],
    *,
    fact: str,
    media: str,
    roles: Dict[str, str],
    round1_votes: Dict[str, float],
    consensus_score: float,
) -> Dict[str, float]:
    """Renvoie les votes révisés. `{}` sur toute défaillance : l'appelant retombe
    alors sur les votes du tour 1, ce qui rend le sentinel inoffensif."""
    if engine is None:
        return {}

    # On donne le SCORE agrégé, jamais le détail nominatif des votes : on veut
    # mesurer la pression du groupe, pas déclencher des alliances entre agents.
    tally = "\n".join(
        f"- {agent} : {roles.get(agent, 'expert généraliste')} — ton vote au tour 1 : {round1_votes.get(agent, 0.0)}"
        for agent in roles
    )
    prompt = (
        f"Second tour de délibération d'un essaim d'experts.\n\n"
        f"Œuvre : '{media}'\n"
        f'Fait : "{fact}"\n\n'
        f"Score de consensus du tour 1 : {consensus_score}\n\n"
        f"Experts et leur vote initial :\n{tally}\n\n"
        f"Chaque expert relit le fait en connaissant ce score. Il peut MAINTENIR "
        f"son vote à l'identique, ou le réviser s'il juge s'être trompé.\n"
        f"Ne révise PAS un vote seulement parce qu'il s'écarte du consensus : un "
        f"désaccord fondé a plus de valeur qu'un ralliement.\n\n"
        f"Retourne un objet JSON contenant le vote révisé de chaque expert dans "
        f"le champ 'votes'."
    )

    try:
        result = engine.generate_structured(
            prompt=prompt,
            response_model=SwarmRevisionVotes,
            system_prompt="Tu arbitres le second tour d'un essaim d'experts.",
        )
        if isinstance(result, dict):
            raw = result.get("votes", {}) or {}
        else:
            raw = getattr(result, "votes", None) or {}
        if not isinstance(raw, dict):
            return {}
        # Un vote hors [0,1] est une réponse cassée : on le laisse tomber plutôt
        # que de le rogner, sinon on fabriquerait une conviction qui n'existe pas.
        return {
            agent: float(vote)
            for agent, vote in raw.items()
            if isinstance(vote, (int, float)) and 0.0 <= float(vote) <= 1.0
        }
    except Exception as exc:
        logger.warning("Tour de révision indisponible (%s) : votes du tour 1 conservés.", exc)
        return {}
```

- [ ] **Step 4: Lancer les tests pour vérifier qu'ils passent**

Run: `"../../../.venv/Scripts/python.exe" -m pytest tests/core/services/test_swarm_revision.py -v`
Expected: PASS (7 tests)

- [ ] **Step 5: Commit**

```bash
git add backend/core/domain/services/swarm/revision.py tests/core/services/test_swarm_revision.py
git commit -m "feat(swarm): tour de revision, repli silencieux sur les votes du tour 1"
```

---

### Task 4: Le journal JSONL

**Files:**
- Create: `backend/core/domain/services/swarm/journal.py`
- Test: `tests/core/services/test_swarm_journal.py`

**Interfaces:**
- Consumes: `DebateFingerprint` et `DebateTrace` de Task 1.
- Produces: `SentinelJournal(path: str)` avec `record(trace: DebateTrace, fingerprint: DebateFingerprint, flipped: bool, mode: str) -> None`. N'élève jamais.

- [ ] **Step 1: Écrire les tests qui échouent**

```python
# tests/core/services/test_swarm_journal.py
import json


def _trace_and_fp():
    from core.domain.services.swarm.debate import (
        AgentVote,
        DebateTrace,
        extract_fingerprint,
    )

    trace = DebateTrace(
        fact="Luffy possède le Gomu Gomu no Mi.",
        media="One Piece",
        votes=(AgentVote("Expert Lore", 0.2, 0.2, 0.9),),
        consensus_score=0.74,
        threshold=0.70,
        accepted=True,
    )
    return trace, extract_fingerprint(trace)


def test_une_ligne_jsonl_par_examen(tmp_path):
    from core.domain.services.swarm.journal import SentinelJournal

    path = tmp_path / "sub" / "sentinel.jsonl"
    journal = SentinelJournal(str(path))
    trace, fp = _trace_and_fp()

    journal.record(trace, fp, flipped=True, mode="active")
    journal.record(trace, fp, flipped=False, mode="active")

    lines = path.read_text(encoding="utf-8").strip().split("\n")
    assert len(lines) == 2
    first = json.loads(lines[0])
    assert first["flipped"] is True
    assert first["mode"] == "active"
    assert first["media"] == "One Piece"
    assert first["fingerprint"]["top_dissent_relevance"] == 0.9


def test_le_fait_est_hache_pas_recopie(tmp_path):
    from core.domain.services.swarm.journal import SentinelJournal

    path = tmp_path / "sentinel.jsonl"
    trace, fp = _trace_and_fp()
    SentinelJournal(str(path)).record(trace, fp, flipped=False, mode="shadow")

    entry = json.loads(path.read_text(encoding="utf-8").strip())
    assert "Gomu Gomu" not in json.dumps(entry)
    assert len(entry["fact_hash"]) == 16


def test_un_chemin_impossible_ne_leve_pas(tmp_path):
    from core.domain.services.swarm.journal import SentinelJournal

    # Un fichier là où le journal attend un dossier : l'écriture échouera.
    blocker = tmp_path / "blocker"
    blocker.write_text("x", encoding="utf-8")
    journal = SentinelJournal(str(blocker / "sentinel.jsonl"))
    trace, fp = _trace_and_fp()

    journal.record(trace, fp, flipped=False, mode="active")  # ne doit pas lever
```

- [ ] **Step 2: Lancer les tests pour vérifier qu'ils échouent**

Run: `"../../../.venv/Scripts/python.exe" -m pytest tests/core/services/test_swarm_journal.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'core.domain.services.swarm.journal'`

- [ ] **Step 3: Écrire l'implémentation minimale**

```python
# backend/core/domain/services/swarm/journal.py
# -*- coding: utf-8 -*-
"""Journal JSONL des examens du sentinel.

C'est le corpus d'entraînement du futur classifieur (cf. spec §7) : il se
constitue en produisant de la valeur, sans chantier d'annotation dédié.
"""

import dataclasses
import hashlib
import json
import logging
import os
from datetime import datetime, timezone

from .debate import DebateFingerprint, DebateTrace

logger = logging.getLogger("animetix.swarm.sentinel")

DEFAULT_JOURNAL_PATH = "data/mlops/datasets/swarm_sentinel.jsonl"


class SentinelJournal:
    def __init__(self, path: str = DEFAULT_JOURNAL_PATH):
        self.path = path

    def record(
        self,
        trace: DebateTrace,
        fingerprint: DebateFingerprint,
        *,
        flipped: bool,
        mode: str,
    ) -> None:
        """N'élève jamais : un journal indisponible ne doit pas casser un consensus."""
        try:
            entry = {
                "ts": datetime.now(timezone.utc).isoformat(),
                "mode": mode,
                "media": trace.media,
                # Le fait n'est pas recopié : le hash suffit à dédupliquer et à
                # recoller un cas au moment de l'annotation, sans dupliquer du
                # contenu déjà stocké ailleurs.
                "fact_hash": hashlib.sha256(
                    trace.fact.encode("utf-8")
                ).hexdigest()[:16],
                "consensus_score": trace.consensus_score,
                "threshold": trace.threshold,
                "accepted": trace.accepted,
                "flipped": flipped,
                "fingerprint": dataclasses.asdict(fingerprint),
                "votes": [dataclasses.asdict(v) for v in trace.votes],
            }
            directory = os.path.dirname(self.path)
            if directory:
                os.makedirs(directory, exist_ok=True)
            with open(self.path, "a", encoding="utf-8") as handle:
                handle.write(json.dumps(entry, ensure_ascii=False) + "\n")
        except Exception as exc:
            logger.warning("Journal du sentinel indisponible (%s).", exc)
```

- [ ] **Step 4: Lancer les tests pour vérifier qu'ils passent**

Run: `"../../../.venv/Scripts/python.exe" -m pytest tests/core/services/test_swarm_journal.py -v`
Expected: PASS (3 tests)

- [ ] **Step 5: Commit**

```bash
git add backend/core/domain/services/swarm/journal.py tests/core/services/test_swarm_journal.py
git commit -m "feat(swarm): journal JSONL des examens du sentinel"
```

---

### Task 5: La façade `MinoritySentinel` et ses modes

**Files:**
- Create: `backend/core/domain/services/swarm/sentinel.py`
- Test: `tests/core/services/test_swarm_sentinel.py`

**Interfaces:**
- Consumes: tout ce qui précède.
- Produces: `SentinelMode` (Enum `OFF`/`SHADOW`/`ACTIVE`), `SentinelOutcome(triggered: bool, flipped: bool, fingerprint: Optional[DebateFingerprint])`, et `MinoritySentinel(engine, decider=None, journal=None, mode=None).review(*, fact, media, roles, votes, weights, consensus_score, threshold, accepted) -> SentinelOutcome`.
- Le mode est lu dans `SWARM_SENTINEL_MODE` quand `mode` n'est pas passé. **Le défaut est passé à `shadow` après la revue (cf. spec §8) ; ce plan a été écrit avec `active`.**

- [ ] **Step 1: Écrire les tests qui échouent**

```python
# tests/core/services/test_swarm_sentinel.py
from unittest.mock import MagicMock


ROLES = {
    "Expert Lore": "véracité du lore",
    "Expert Visuel": "cohérence visuelle",
    "Avocat du Diable": "scepticisme",
}


def _engine_returning(votes):
    from core.domain.services.swarm.revision import SwarmRevisionVotes

    engine = MagicMock()
    engine.generate_structured.return_value = SwarmRevisionVotes(votes=votes)
    return engine


def _review(sentinel, **overrides):
    kwargs = dict(
        fact="Un fait",
        media="Une œuvre",
        roles=ROLES,
        votes={"Expert Lore": 0.15, "Expert Visuel": 0.95, "Avocat du Diable": 0.1},
        weights={"Expert Lore": 0.9, "Expert Visuel": 0.6, "Avocat du Diable": 0.15},
        consensus_score=0.74,
        threshold=0.70,
        accepted=True,
    )
    kwargs.update(overrides)
    return sentinel.review(**kwargs)


def test_le_cas_nominal_renverse_en_mode_actif():
    from core.domain.services.swarm.sentinel import MinoritySentinel, SentinelMode

    engine = _engine_returning({"Expert Lore": 0.15, "Expert Visuel": 0.95})
    outcome = _review(MinoritySentinel(engine, mode=SentinelMode.ACTIVE))

    assert outcome.triggered is True
    assert outcome.flipped is True
    assert outcome.fingerprint is not None


def test_le_mode_shadow_examine_mais_ne_renverse_pas():
    from core.domain.services.swarm.sentinel import MinoritySentinel, SentinelMode

    engine = _engine_returning({"Expert Lore": 0.15, "Expert Visuel": 0.95})
    outcome = _review(MinoritySentinel(engine, mode=SentinelMode.SHADOW))

    assert outcome.triggered is True
    assert outcome.flipped is False
    engine.generate_structured.assert_called_once()


def test_le_mode_off_n_appelle_pas_le_moteur():
    from core.domain.services.swarm.sentinel import MinoritySentinel, SentinelMode

    engine = _engine_returning({})
    outcome = _review(MinoritySentinel(engine, mode=SentinelMode.OFF))

    assert outcome.triggered is False
    assert outcome.flipped is False
    engine.generate_structured.assert_not_called()


def test_un_consensus_franc_n_appelle_pas_le_moteur():
    from core.domain.services.swarm.sentinel import MinoritySentinel, SentinelMode

    engine = _engine_returning({})
    outcome = _review(
        MinoritySentinel(engine, mode=SentinelMode.ACTIVE), consensus_score=0.95
    )

    assert outcome.triggered is False
    engine.generate_structured.assert_not_called()


def test_un_rejet_n_appelle_pas_le_moteur():
    from core.domain.services.swarm.sentinel import MinoritySentinel, SentinelMode

    engine = _engine_returning({})
    outcome = _review(
        MinoritySentinel(engine, mode=SentinelMode.ACTIVE),
        consensus_score=0.55,
        accepted=False,
    )

    assert outcome.triggered is False
    engine.generate_structured.assert_not_called()


def test_le_ralliement_du_dissident_annule_le_renversement():
    from core.domain.services.swarm.sentinel import MinoritySentinel, SentinelMode

    # L'Expert Lore s'opposait, puis se rallie au tour 2 -> plus de dissident tenu.
    engine = _engine_returning({"Expert Lore": 0.92, "Expert Visuel": 0.95})
    outcome = _review(MinoritySentinel(engine, mode=SentinelMode.ACTIVE))

    assert outcome.triggered is True
    assert outcome.flipped is False


def test_l_avocat_du_diable_seul_opposant_ne_renverse_jamais():
    from core.domain.services.swarm.sentinel import MinoritySentinel, SentinelMode

    engine = _engine_returning({"Expert Lore": 0.95, "Expert Visuel": 0.95})
    outcome = _review(
        MinoritySentinel(engine, mode=SentinelMode.ACTIVE),
        votes={"Expert Lore": 0.95, "Expert Visuel": 0.95, "Avocat du Diable": 0.02},
    )

    assert outcome.flipped is False


def test_une_exception_interne_laisse_le_verdict_intact():
    from core.domain.services.swarm.sentinel import MinoritySentinel, SentinelMode

    engine = MagicMock()
    engine.generate_structured.side_effect = RuntimeError("brain HS")
    decider = MagicMock()
    decider.should_flip.side_effect = RuntimeError("decideur casse")

    outcome = _review(
        MinoritySentinel(engine, decider=decider, mode=SentinelMode.ACTIVE)
    )
    assert outcome.flipped is False


def test_le_mode_est_lu_dans_l_environnement(monkeypatch):
    from core.domain.services.swarm.sentinel import MinoritySentinel, SentinelMode

    monkeypatch.setenv("SWARM_SENTINEL_MODE", "shadow")
    assert MinoritySentinel(MagicMock()).mode is SentinelMode.SHADOW

    monkeypatch.setenv("SWARM_SENTINEL_MODE", "n_importe_quoi")
    assert MinoritySentinel(MagicMock()).mode is SentinelMode.ACTIVE

    monkeypatch.delenv("SWARM_SENTINEL_MODE", raising=False)
    assert MinoritySentinel(MagicMock()).mode is SentinelMode.ACTIVE
```

- [ ] **Step 2: Lancer les tests pour vérifier qu'ils échouent**

Run: `"../../../.venv/Scripts/python.exe" -m pytest tests/core/services/test_swarm_sentinel.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'core.domain.services.swarm.sentinel'`

- [ ] **Step 3: Écrire l'implémentation minimale**

```python
# backend/core/domain/services/swarm/sentinel.py
# -*- coding: utf-8 -*-
"""Façade du Minority Sentinel : le seul point d'entrée pour les appelants."""

import logging
import os
from dataclasses import dataclass
from enum import Enum
from typing import Any, Dict, Optional

from .debate import AgentVote, DebateFingerprint, DebateTrace, extract_fingerprint
from .decider import MARGIN_BAND, FlipDecider, RuleBasedDecider
from .journal import SentinelJournal
from .revision import run_revision_round

logger = logging.getLogger("animetix.swarm.sentinel")


class SentinelMode(str, Enum):
    OFF = "off"
    SHADOW = "shadow"
    ACTIVE = "active"


@dataclass(frozen=True)
class SentinelOutcome:
    triggered: bool
    flipped: bool
    fingerprint: Optional[DebateFingerprint] = None


def _mode_from_env() -> SentinelMode:
    raw = os.getenv("SWARM_SENTINEL_MODE", SentinelMode.ACTIVE.value).strip().lower()
    try:
        return SentinelMode(raw)
    except ValueError:
        # Une valeur inconnue ne doit pas désactiver silencieusement le sentinel.
        logger.warning("SWARM_SENTINEL_MODE='%s' inconnu : mode actif conservé.", raw)
        return SentinelMode.ACTIVE


class MinoritySentinel:
    def __init__(
        self,
        engine: Optional[Any],
        decider: Optional[FlipDecider] = None,
        journal: Optional[SentinelJournal] = None,
        mode: Optional[SentinelMode] = None,
    ):
        self.engine = engine
        self.decider = decider or RuleBasedDecider()
        self.journal = journal or SentinelJournal()
        self.mode = mode or _mode_from_env()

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
        d'origine tient, ce qui est exactement le comportement d'avant."""
        if self.mode is SentinelMode.OFF:
            return SentinelOutcome(triggered=False, flipped=False)

        # Déclencheur UNILATÉRAL : seule une acceptation à marge fine peut être
        # renversée, donc lancer un tour 2 ailleurs serait payer un appel LLM
        # pour une décision impossible.
        margin = consensus_score - threshold
        if not (accepted and 0.0 <= margin <= MARGIN_BAND):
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
            trace = DebateTrace(
                fact=fact,
                media=media,
                votes=tuple(
                    AgentVote(
                        agent=agent,
                        round1=vote,
                        # Un agent absent de la réponse garde son vote du tour 1.
                        round2=revised.get(agent, vote),
                        weight=weights.get(agent, 0.0),
                    )
                    for agent, vote in votes.items()
                ),
                consensus_score=consensus_score,
                threshold=threshold,
                accepted=accepted,
            )
            fingerprint = extract_fingerprint(trace)
            should_flip = bool(self.decider.should_flip(fingerprint))
            flipped = should_flip and self.mode is SentinelMode.ACTIVE
            self.journal.record(
                trace, fingerprint, flipped=flipped, mode=self.mode.value
            )
            return SentinelOutcome(
                triggered=True, flipped=flipped, fingerprint=fingerprint
            )
        except Exception as exc:
            logger.warning("Sentinel indisponible (%s) : verdict d'origine conservé.", exc)
            return SentinelOutcome(triggered=False, flipped=False)
```

- [ ] **Step 4: Lancer les tests pour vérifier qu'ils passent**

Run: `"../../../.venv/Scripts/python.exe" -m pytest tests/core/services/test_swarm_sentinel.py -v`
Expected: PASS (9 tests)

- [ ] **Step 5: Commit**

```bash
git add backend/core/domain/services/swarm/sentinel.py tests/core/services/test_swarm_sentinel.py
git commit -m "feat(swarm): facade MinoritySentinel, modes off/shadow/active"
```

---

### Task 6: Brancher sur `get_paxos_diagnostics`

**Files:**
- Modify: `backend/core/domain/services/swarm_consensus.py` (imports en tête ; `__init__` ; fin de `get_paxos_diagnostics`, actuellement lignes 339-374)
- Test: `tests/core/services/test_swarm_consensus_sentinel.py`

**Interfaces:**
- Consumes: `MinoritySentinel`, `SentinelMode` de Task 5.
- Produces: la réponse de `get_paxos_diagnostics` gagne une clé `sentinel` (toujours présente ; `{"triggered": False}` quand aucun examen n'a eu lieu). Quand le verdict est renversé, `phases.learn.paxos_state` vaut `"OVERTURNED"` et `is_recorded` passe à `False`.

- [ ] **Step 1: Écrire les tests qui échouent**

```python
# tests/core/services/test_swarm_consensus_sentinel.py
from unittest.mock import MagicMock

import pytest


# Le panel complet : il en FAUT sept. Avec le gating MoE, un dissident très
# pertinent porte un poids élevé, donc il tire la moyenne vers le bas avec
# force — il faut assez de masse favorable pour que le consensus reste dans la
# bande [0,70 ; 0,78] malgré lui. Arithmétique vérifiée ci-dessous.
AGENTS = [
    "Expert Visuel",
    "Expert Sonore",
    "Expert Lore",
    "Expert Combat",
    "Expert Émotion",
    "Historien Otaku",
    "Avocat du Diable",
]

SUPPORTERS = [a for a in AGENTS if a not in ("Expert Lore", "Avocat du Diable")]

# Poids bruts : le routeur juge l'Expert Lore central (0.5 -> effectif 0.6,
# au-dessus de RELEVANCE_MIN=0.55), les autres marginaux (0.1 -> effectif 0.28).
# L'Avocat du Diable est forcé à 0.15 par l'orchestrateur, hors routage.
RAW_WEIGHTS = {a: 0.1 for a in SUPPORTERS}
RAW_WEIGHTS["Expert Lore"] = 0.5
RAW_WEIGHTS["Avocat du Diable"] = 0.1

# Votes : l'Expert Lore s'oppose (0.2 -> confiance 0.8), les autres approuvent.
# Score pondéré résultant = 0.7372, soit une marge de 0.0372 : accepté, mais de
# justesse — exactement la tranche où le sentinel doit se réveiller.
VOTES = {a: 0.95 for a in SUPPORTERS}
VOTES["Expert Lore"] = 0.2
VOTES["Avocat du Diable"] = 0.9


def _orchestrator(engine, mode):
    from core.domain.services.swarm.sentinel import MinoritySentinel
    from core.domain.services.swarm_consensus import SwarmConsensusOrchestrator

    orchestrator = SwarmConsensusOrchestrator(
        inference_engine=engine, agent_names=AGENTS
    )
    orchestrator.sentinel = MinoritySentinel(
        engine, journal=MagicMock(), mode=mode
    )
    return orchestrator


def _engine(round1_weights, round1_votes, round2_votes):
    """Le moteur répond d'abord à l'évaluation MoE, puis au tour de révision."""
    from core.domain.services.swarm.revision import SwarmRevisionVotes
    from core.domain.services.swarm_consensus import SwarmConsensusEvaluation

    engine = MagicMock()
    engine.generate_structured.side_effect = [
        SwarmConsensusEvaluation(weights=round1_weights, votes=round1_votes),
        SwarmRevisionVotes(votes=round2_votes),
    ]
    return engine


def test_la_precondition_du_scenario_tient():
    """Garde-fou : si l'arithmétique de pondération change, ce test tombe AVANT
    le test de renversement, et dit pourquoi."""
    from core.domain.services.swarm.sentinel import SentinelMode

    engine = _engine(RAW_WEIGHTS, VOTES, VOTES)
    result = _orchestrator(engine, SentinelMode.OFF).get_paxos_diagnostics(
        fact="Un fait douteux", media_title="One Piece"
    )

    score = result["consensus_score"]
    assert score == pytest.approx(0.7372, abs=1e-3), (
        "le scénario doit produire une ACCEPTATION à marge fine ; "
        f"score obtenu = {score}"
    )
    assert result["weights"]["Expert Lore"] == pytest.approx(0.6)


def test_le_faux_fait_accepte_de_justesse_est_renverse():
    from core.domain.services.swarm.sentinel import SentinelMode

    # L'Expert Lore est le seul dissident, le routeur le juge central (0.6),
    # et il TIENT son vote au tour 2 (mêmes votes rendus).
    engine = _engine(RAW_WEIGHTS, VOTES, VOTES)
    result = _orchestrator(engine, SentinelMode.ACTIVE).get_paxos_diagnostics(
        fact="Un fait douteux", media_title="One Piece"
    )

    assert result["sentinel"]["triggered"] is True
    assert result["sentinel"]["flipped"] is True
    assert result["is_recorded"] is False
    assert result["phases"]["learn"]["paxos_state"] == "OVERTURNED"
    assert result["sentinel"]["fingerprint"]["top_dissent_relevance"] == pytest.approx(0.6)


def test_le_dissident_qui_se_rallie_ne_renverse_pas():
    from core.domain.services.swarm.sentinel import SentinelMode

    # Même scénario, mais au tour 2 l'Expert Lore rejoint la majorité.
    rallied = dict(VOTES)
    rallied["Expert Lore"] = 0.9
    engine = _engine(RAW_WEIGHTS, VOTES, rallied)
    result = _orchestrator(engine, SentinelMode.ACTIVE).get_paxos_diagnostics(
        fact="Un fait douteux", media_title="One Piece"
    )

    assert result["sentinel"]["triggered"] is True
    assert result["sentinel"]["flipped"] is False
    assert result["is_recorded"] is True


def test_le_bloc_sentinel_est_toujours_present():
    from core.domain.services.swarm.sentinel import SentinelMode

    engine = MagicMock()
    engine.generate_structured.side_effect = RuntimeError("pas de LLM")
    result = _orchestrator(engine, SentinelMode.ACTIVE).get_paxos_diagnostics(
        fact="Un fait", media_title="Bleach"
    )

    # Le moteur est HS : le consensus retombe sur les votes simulés, et le bloc
    # doit exister quand même — un lab qui affiche le sentinel ne doit jamais
    # tomber sur une clé absente.
    assert set(result["sentinel"]) >= {"triggered", "flipped", "mode"}
    assert result["sentinel"]["flipped"] is False
    assert result["phases"]["learn"]["paxos_state"] in ("DECIDED", "REJECTED")


def test_le_mode_off_laisse_le_verdict_d_origine():
    from core.domain.services.swarm.sentinel import SentinelMode

    engine = _engine(RAW_WEIGHTS, VOTES, VOTES)
    result = _orchestrator(engine, SentinelMode.OFF).get_paxos_diagnostics(
        fact="Un fait douteux", media_title="One Piece"
    )

    assert result["sentinel"]["triggered"] is False
    assert result["sentinel"]["flipped"] is False
    # Le verdict reste celui du seuil pondéré, jamais OVERTURNED...
    assert result["phases"]["learn"]["paxos_state"] in ("DECIDED", "REJECTED")
    assert result["is_recorded"] == (result["consensus_score"] >= 0.70)
    # ...et surtout : AUCUN second appel au moteur, donc aucun coût ajouté.
    assert engine.generate_structured.call_count == 1
```

- [ ] **Step 2: Lancer les tests pour vérifier qu'ils échouent**

Run: `"../../../.venv/Scripts/python.exe" -m pytest tests/core/services/test_swarm_consensus_sentinel.py -v`
Expected: FAIL — `KeyError: 'sentinel'`

- [ ] **Step 3: Ajouter l'import et l'attribut**

Dans `backend/core/domain/services/swarm_consensus.py`, après la ligne `from pydantic import BaseModel, Field` :

```python
from .swarm.sentinel import MinoritySentinel  # noqa: E402
```

Puis à la fin de `__init__` (après `self.inference_engine = inference_engine`) :

```python
        # Couche de garde par-dessus le consensus : elle n'agit que sur les
        # acceptations à marge fine et ne peut jamais casser un verdict.
        self.sentinel = MinoritySentinel(inference_engine)
```

- [ ] **Step 4: Brancher le sentinel dans `get_paxos_diagnostics`**

Remplacer le bloc `outcome = {...}` puis le `return {...}` (fin de la méthode) par :

```python
        review = self.sentinel.review(
            fact=fact,
            media=media_title,
            roles=self.AGENT_ROLES,
            votes=votes,
            weights=weights,
            consensus_score=consensus_score,
            threshold=0.70,
            accepted=consensus_achieved,
        )
        if review.flipped:
            consensus_achieved = False

        outcome = {
            "consensus_achieved": consensus_achieved,
            "consensus_score": consensus_score,
            "paxos_state": (
                "OVERTURNED"
                if review.flipped
                else ("DECIDED" if consensus_achieved else "REJECTED")
            ),
            "message": (
                "Fact integrated to Knowledge Graph"
                if consensus_achieved
                else (
                    "Consensus overturned: a domain expert held its dissent"
                    if review.flipped
                    else "Consensus not reached"
                )
            ),
        }

        sentinel_block: Dict[str, Any] = {
            "triggered": review.triggered,
            "flipped": review.flipped,
            "mode": self.sentinel.mode.value,
        }
        if review.fingerprint is not None:
            sentinel_block["fingerprint"] = dataclasses.asdict(review.fingerprint)

        return {
            "fact": fact,
            "media": media_title,
            "phases": {
                "prepare": prepare_phase,
                "accept": accept_phase,
                "learn": outcome,
            },
            "is_recorded": consensus_achieved,
            "consensus_score": consensus_score,
            "votes": votes,
            "weights": weights,
            "sentinel": sentinel_block,
        }
```

Ajouter `import dataclasses  # noqa: E402` en tête du fichier, avec les autres imports.

- [ ] **Step 5: Lancer les tests pour vérifier qu'ils passent**

Run: `"../../../.venv/Scripts/python.exe" -m pytest tests/core/services/test_swarm_consensus_sentinel.py -v`
Expected: PASS (5 tests)

Si `test_la_precondition_du_scenario_tient` échoue, **ne touche pas aux assertions du renversement** : c'est l'arithmétique de pondération de `get_paxos_diagnostics` qui a changé, et il faut recalculer `RAW_WEIGHTS`/`VOTES` pour retomber dans la bande `[0,70 ; 0,78]`.

- [ ] **Step 6: Vérifier la non-régression**

Run: `"../../../.venv/Scripts/python.exe" -m pytest tests/pipeline/test_quantum_swarm.py tests/api/test_labs_coverage.py -v`
Expected: PASS — les 6 tests swarm existants et la couverture labs, **sans modification**.

- [ ] **Step 7: Lancer toute la suite touchée + le lint**

```bash
"../../../.venv/Scripts/python.exe" -m pytest tests/core/services/ tests/pipeline/test_quantum_swarm.py -q
"../../../.venv/Scripts/python.exe" -m ruff check backend/core/domain/services/swarm/ backend/core/domain/services/swarm_consensus.py
```

Expected: tous verts, ruff sans erreur.

- [ ] **Step 8: Commit**

```bash
git add backend/core/domain/services/swarm_consensus.py tests/core/services/test_swarm_consensus_sentinel.py
git commit -m "feat(swarm): branche le Minority Sentinel sur get_paxos_diagnostics"
```

---

### Task 7: Documenter et signaler le code mort

**Files:**
- Modify: `TODO.md` (section 🟡 Moyens, sous-section « Veille recherche »)
- Modify: `docs/specs/2026-08-06-minority-sentinel-design.md` (marquer le spec comme livré)

- [ ] **Step 1: Cocher la piste dans TODO.md**

Remplacer l'item `- [ ] **Consensus du swarm : la majorité écrase les minorités correctes**` par `- [x]`, en conservant le corps, et ajouter à la fin de son bloc :

```markdown
  - **Livré le 2026-08-06** (branche `worktree-minority-sentinel`) — `backend/core/domain/services/swarm/`, branché sur `get_paxos_diagnostics`. Règle explicite biaisée haute-précision derrière un `Protocol` ; journal JSONL dans `data/mlops/datasets/swarm_sentinel.jsonl` qui constitue le corpus du futur classifieur. `SWARM_SENTINEL_MODE` = `off`/`shadow`/`active` (**défaut `shadow`**, révisé après la revue finale).
  - **Constaté en passant** : `SwarmConsensusOrchestrator.propose_fact()` fait bien le vote majoritaire du papier mais **n'a aucun appelant en production** — candidat à suppression, chantier séparé.
```

- [ ] **Step 2: Ajouter l'item de code mort**

Dans la section 🟢 Faibles, sous « Audit dette 2026-08-05 » :

```markdown
- [ ] **`SwarmConsensusOrchestrator.propose_fact()` est mort** — vote majoritaire brut, aucun appelant hors tests (vérifié le 2026-08-06). Il double la logique de `get_paxos_diagnostics` avec une autre arithmétique (majorité au seuil 0,6 contre moyenne pondérée au seuil 0,70), ce qui rend le service ambigu à lire. Le supprimer avec ses 3 tests, ou le documenter comme API publique si quelque chose d'externe l'appelle.
```

- [ ] **Step 3: Commit**

```bash
git add TODO.md docs/specs/2026-08-06-minority-sentinel-design.md
git commit -m "docs(swarm): Minority Sentinel livre, propose_fact signale comme mort"
```

---

## Self-Review

**Couverture du spec :**

| Exigence du spec | Tâche |
|---|---|
| §3 module `swarm/`, 5 unités | Tasks 1-5 |
| §4 déclencheur unilatéral (acceptation à marge fine) | Task 5 (`review`), testé Task 5 steps 4-5 |
| §5 tour de révision + repli sur le tour 1 | Task 3 |
| §6 empreinte (10 features) | Task 1 |
| §6 exclusion de l'Avocat du Diable | Task 1 (`DEVILS_ADVOCATE`), testé Tasks 1 et 5 |
| §6 les 4 clauses + seuils nommés | Task 2 |
| §7 journal JSONL + `Protocol` substituable | Tasks 4 et 2 |
| §8 `SWARM_SENTINEL_MODE`, jamais casser le consensus | Task 5 |
| §8 bloc `sentinel` toujours présent | Task 6 |
| §9 les 9 familles de tests | Tasks 1-6 |
| §10 `propose_fact` non modifié, signalé | Task 7 |

**Placeholders :** aucun « TBD », aucun « gérer les cas limites » — chaque étape porte son code.

**Cohérence des types :** `DebateFingerprint` a les mêmes 10 champs en Task 1 (définition), Task 2 (`_fp()` du test), Task 4 (`dataclasses.asdict`) et Task 6 (sérialisation). `run_revision_round` a la même signature à mots-clés en Tasks 3 et 5. `SentinelMode` est importé depuis `sentinel.py` en Tasks 5 et 6.

**Un écart assumé :** Task 6 injecte le sentinel en écrasant `orchestrator.sentinel` dans les tests plutôt que par le constructeur. C'est délibéré — ajouter un paramètre au constructeur changerait la signature publique utilisée par le conteneur DI (`containers/core_services.py:382`), pour un gain nul.
