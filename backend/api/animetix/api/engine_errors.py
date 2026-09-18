"""Un seul rendu pour « le moteur n'a pas répondu » dans les vues des labs.

Trois cas, trois messages, jamais un 500 muet : le budget de la requête est
épuisé (`RequestBudgetExceededError`), le moteur charge encore son modèle
(`EngineWarmingUpError`), ou aucun moteur ne sert (tout autre
`InfrastructureError`). Aucun des trois ne facture : les vues appellent
`ensure_berrix` avant et `deduct_berrix` après le travail.
"""

from __future__ import annotations

from core.domain.entities.exceptions import (
    EngineWarmingUpError,
    RequestBudgetExceededError,
)
from rest_framework.response import Response

WARMING_UP_MESSAGE = (
    "Le moteur se réveille et charge son modèle. Réessayez dans quelques minutes."
)
BUDGET_MESSAGE = (
    "La demande a dépassé le temps alloué ({budget:.0f} s) : rien n'a été débité. "
    "Réessayez quand le moteur est chaud, ou avec une demande plus courte."
)


def engine_unavailable(
    exc: Exception, *, code: str, message: str, budget_s: float | None = None
) -> Response:
    """503 typé pour une panne du moteur, selon sa nature."""
    if isinstance(exc, RequestBudgetExceededError):
        from core.utils.request_budget import default_budget_s

        budget = default_budget_s() if budget_s is None else budget_s
        return Response(
            {
                "error": "budget_exceeded",
                "message": BUDGET_MESSAGE.format(budget=budget),
            },
            status=503,
        )
    if isinstance(exc, EngineWarmingUpError):
        return Response(
            {"error": "warming_up", "message": WARMING_UP_MESSAGE}, status=503
        )
    return Response({"error": code, "message": message}, status=503)
