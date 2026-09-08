from core.ports.usage_port import UsagePort
from dependency_injector.wiring import Provide, inject
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from animetix.api.dependencies import get_session_service

from ...containers import Container

"""Akinetix « RL » — ces vues servent le moteur Akinetix CLASSIQUE.

Le vrai agent existe (`core.domain.services.akinetix_rl_service`, fournisseur
`Container.core.akinetix_rl_env_service`) mais n'est branché nulle part, et son
contrat diffère de celui attendu ici : ni `get_state`, ni `save_state`, et un
état rendu en `dict` là où ces vues attendent un modèle avec `.current_q`.

Jusqu'au 2026-09-07, ces vues prélevaient malgré tout **12 Bx**
(`FEATURE_BX_COSTS["akinetix_rl"]`, rangé sous « GPU-backed games ») et
journalisaient `engine="akinetix-rl-agent"` — pour l'algorithme CPU que le mode
Akinetix normal sert gratuitement. Le prélèvement et l'étiquette ont été retirés :
on ne fait pas payer ce qu'on ne fournit pas, et on ne journalise pas un moteur
qui n'a pas tourné. `tests/api/games/test_akinetix_rl_honesty.py` tient cette
position et échouera le jour où le vrai chemin sera câblé — c'est voulu, il
faudra alors rétablir la facturation en même temps que le service.
"""


class AkinetixRLStateView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    @inject
    def get(
        self, request, akinetix_expert_service=Provide[Container.core.akinetix_service]
    ):
        session_service = get_session_service(request)
        port = session_service.port
        state = akinetix_expert_service.get_state(port)
        if not state.current_q:
            return Response(
                {"error": "No RL session in progress"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return Response(state.model_dump() if hasattr(state, "model_dump") else state)


class AkinetixRLStartView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    @inject
    def post(
        self,
        request,
        catalog_service=Provide[Container.core.catalog_service],
        akinetix_expert_service=Provide[Container.core.akinetix_service],
        usage_port: UsagePort = Provide[Container.infrastructure.usage_port],
    ):
        session_service = get_session_service(request)
        port = session_service.port

        # Quota Check
        tier = getattr(request, "user_tier", "free")
        if not usage_port.check_quota(request.user.id, tier):
            return Response(
                {"error": "Daily AI quota exceeded."}, status=status.HTTP_403_FORBIDDEN
            )

        media_type = request.data.get("media_type", port.get("media_type", "Anime"))
        port.set("media_type", media_type)

        catalog = catalog_service.load_data(media_type)
        if not catalog:
            return Response(
                {"error": "Catalog not found"}, status=status.HTTP_404_NOT_FOUND
            )

        state = akinetix_expert_service.start_new_game(catalog["db"])
        akinetix_expert_service.save_state(port, state)

        # Le moteur réellement exécuté est le service Akinetix CLASSIQUE, injecté
        # ci-dessus. Journaliser « akinetix-rl-agent » nommait un moteur absent et
        # faussait toute mesure d'usage ultérieure.
        usage_port.log_usage(
            engine="akinetix-classic-cpu", units=1, user_id=request.user.id
        )

        return Response(state.model_dump() if hasattr(state, "model_dump") else state)


class AkinetixRLAnswerView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    @inject
    def post(
        self,
        request,
        catalog_service=Provide[Container.core.catalog_service],
        akinetix_expert_service=Provide[Container.core.akinetix_service],
        usage_port: UsagePort = Provide[Container.infrastructure.usage_port],
    ):
        session_service = get_session_service(request)
        port = session_service.port
        state = akinetix_expert_service.get_state(port)
        if not state.current_q:
            return Response(
                {"error": "No RL session in progress"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Quota Check
        tier = getattr(request, "user_tier", "free")
        if not usage_port.check_quota(request.user.id, tier):
            return Response(
                {"error": "Daily AI quota exceeded."}, status=status.HTTP_403_FORBIDDEN
            )

        answer = request.data.get("answer")
        media_type = port.get("media_type", "Anime")

        catalog = catalog_service.load_data(media_type)
        if not catalog:
            return Response(
                {"error": "Catalog not found"}, status=status.HTTP_404_NOT_FOUND
            )

        new_state = akinetix_expert_service.process_answer(catalog["db"], state, answer)
        akinetix_expert_service.save_state(port, new_state)

        # Même correction qu'au démarrage : c'est le service classique qui répond.
        usage_port.log_usage(
            engine="akinetix-classic-cpu", units=1, user_id=request.user.id
        )

        return Response(
            new_state.model_dump() if hasattr(new_state, "model_dump") else new_state
        )
