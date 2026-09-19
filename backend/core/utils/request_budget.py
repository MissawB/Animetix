"""Budget de temps d'une requête qui enchaîne des appels au moteur.

Pourquoi : un lab comme Tree-of-Thoughts fait une quinzaine d'appels au 27B ;
chaque appel a son propre délai (180 s), leur somme n'en a aucun. En prod le
2026-09-18, ToT a été coupé deux fois par Cloud Run à 300 s, et le
contrefactuel a facturé après la coupure. Le domaine, lui, coupe encore plus
tôt : 125 s mesurés à travers le Worker Cloudflare (neuf requêtes sur neuf),
contre 300 s en direct sur run.app — d'où le défaut de 110 s.

Comment : une échéance dans une `ContextVar`, posée par la vue avec
`request_budget()`, lue par `BrainAPIAdapter._post` (qui borne son délai HTTP
au temps restant) et par `FallbackInferenceAdapter._attempt` (qui lève
`RequestBudgetExceededError` plutôt que d'essayer un moteur de plus quand il
ne reste rien). Sans échéance posée, rien ne change.
"""

from __future__ import annotations

import contextlib
import os
import time
from contextvars import ContextVar
from typing import Iterator, Optional

from core.domain.entities.exceptions import RequestBudgetExceededError

_deadline: ContextVar[Optional[float]] = ContextVar("request_deadline", default=None)


def default_budget_s() -> float:
    """Le défaut suit ce que le chemin le plus court coupe : 110 s sous les
    125 s du domaine. `LAB_REQUEST_BUDGET_S` le règle sans redéployer."""
    return float(os.getenv("LAB_REQUEST_BUDGET_S", "110"))


@contextlib.contextmanager
def request_budget(seconds: Optional[float] = None) -> Iterator[float]:
    """Pose l'échéance pour la durée du bloc et rend le budget en secondes.

    Imbriqué : sans argument, le bloc HÉRITE d'une échéance déjà posée (une vue
    à chaîne sous l'appel long en flux garde les 840 s de l'enveloppeur, pas
    ses 110 s par défaut) ; un budget explicite ne peut que raccourcir.
    """
    outer = _deadline.get()
    now = time.monotonic()
    if seconds is None:
        deadline = outer if outer is not None else now + default_budget_s()
    else:
        deadline = now + float(seconds)
        if outer is not None:
            deadline = min(deadline, outer)
    token = _deadline.set(deadline)
    try:
        yield max(0.0, deadline - now)
    finally:
        _deadline.reset(token)


def remaining_seconds() -> Optional[float]:
    """Temps restant, ou `None` hors de tout budget."""
    deadline = _deadline.get()
    if deadline is None:
        return None
    return deadline - time.monotonic()


def check_budget(what: str) -> None:
    """Lève si le budget est épuisé — à appeler AVANT un appel au moteur."""
    left = remaining_seconds()
    if left is not None and left <= 0:
        raise RequestBudgetExceededError(
            f"{what} : budget de temps de la requête épuisé"
        )


def bounded_timeout(timeout: float) -> float:
    """Le délai HTTP d'un appel ne doit pas dépasser ce qu'il reste au budget.
    Plancher de 1 s : un délai nul ou négatif ferait lever httpx pour une
    autre raison que la nôtre."""
    left = remaining_seconds()
    if left is None:
        return timeout
    return max(1.0, min(timeout, left))
