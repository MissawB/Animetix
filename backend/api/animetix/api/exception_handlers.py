"""Traduit les exceptions de DOMAINE en réponses HTTP justes.

Sans ce gestionnaire, `QuotaExceededError` — levée par `LLMService.generate`
quand l'utilisateur a épuisé son quota IA quotidien — tombait dans le
`except Exception` des vues et rendait **500 Internal Server Error**.

Deux conséquences, et la seconde est la pire :

- l'utilisateur lit « erreur interne » là où il devrait lire « revenez
  demain » ;
- côté exploitation, une limite atteinte est comptée comme une panne. Un
  tableau de bord d'erreurs 5xx mélange donc du fonctionnement normal à de
  vrais incidents, et le bruit finit par masquer le signal.

Pourquoi ici, et pas dans chaque vue : le mapping est **unique** (un quota
atteint est un 429, il n'a pas d'autre traduction raisonnable), et il y a plus
de vingt routes payantes. Rattraper vue par vue obligerait chaque nouvelle
route à y penser — et celle qui oublierait rendrait un 500 sans que rien ne le
signale.

Tout le reste est délégué à DRF, y compris ce qu'il ne connaît pas : il rend
alors `None`, Django produit son 500, et c'est le comportement voulu. Traduire
l'inconnu masquerait de vrais bugs.
"""

from core.domain.entities.exceptions import QuotaExceededError
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler


def domain_exception_handler(exc, context):
    """Gestionnaire d'exceptions de DRF, augmenté du domaine."""
    if isinstance(exc, QuotaExceededError):
        # Le message du service est utile (« You have reached your daily AI
        # limit. ») : l'écraser par un générique reviendrait à reintroduire le
        # problème que ce gestionnaire corrige.
        return Response(
            {"error": "quota_exceeded", "message": str(exc)},
            status=status.HTTP_429_TOO_MANY_REQUESTS,
        )

    return drf_exception_handler(exc, context)
