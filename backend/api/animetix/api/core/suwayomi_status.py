"""État du service Suwayomi, pour que le front puisse l'afficher sans deviner.

Séparé de `suwayomi.py`, qui approche déjà les 700 lignes et n'a aucune raison
d'accueillir une vue qui ne parle pas à l'adaptateur Suwayomi.

Cet endpoint existe surtout pour le lecteur : les pages de manga arrivent par
des balises `<img>` vers le proxy, et une `<img>` ne sait pas lire un corps
JSON. Sans lui, le lecteur ne peut pas distinguer « ça démarre » de « c'est
cassé ».
"""

from core.config import settings as app_settings
from core.ports.compute_lifecycle_port import WakeState
from rest_framework import permissions
from rest_framework.response import Response
from rest_framework.views import APIView

from .suwayomi import _lifecycle


class SuwayomiStatusView(APIView):
    """GET : état, sans effet de bord. POST : réveil, pour un compte connecté.

    Les deux verbes ne portent pas la même permission — d'où `get_permissions`
    plutôt qu'un `permission_classes` unique.
    """

    def get_permissions(self):
        if self.request.method == "POST":
            return [permissions.IsAuthenticated()]
        return [permissions.AllowAny()]

    @staticmethod
    def _payload(state: WakeState) -> dict:
        return {
            "state": state.value,
            "retry_after": app_settings.SUWAYOMI_RETRY_AFTER_SECONDS,
        }

    def get(self, request):
        # `peek` et non `ensure_awake` : un GET public qui allume une machine
        # serait rallumé en boucle par n'importe quel robot d'indexation.
        return Response(self._payload(_lifecycle().peek()))

    def post(self, request):
        return Response(self._payload(_lifecycle().ensure_awake()))
