"""Consommation IA d'un membre : ce que la page « /auth/usage/ » lit.

La page et son type `AIUsageData` existaient depuis juin ; cette route, non.
Tant que `ProfileViewSet` avait une route de détail, `profiles/usage/`
résolvait dessus (« usage » pris pour un identifiant) et la garde d'URL
restait verte à tort ; `987dbe84` a fermé le détail, la garde a rougi, et la
vue existe enfin. Lecture seule, rien n'est facturé.
"""

from core.ports.usage_port import UsagePort
from dependency_injector.wiring import Provide, inject
from rest_framework import permissions
from rest_framework.decorators import action
from rest_framework.response import Response

from ...containers import Container

HISTORY_DAYS = 7


class ProfileUsageMixin:
    """Action montée sur `ProfileViewSet` — voir profiles.py."""

    @action(
        detail=False, methods=["get"], permission_classes=[permissions.IsAuthenticated]
    )
    @inject
    def usage(
        self,
        request,
        usage_port: UsagePort = Provide[Container.infrastructure.usage_port],
    ):
        profile = request.user.profile
        return Response(
            usage_port.get_usage_summary(
                request.user.id, tier=profile.tier, days=HISTORY_DAYS
            )
        )
