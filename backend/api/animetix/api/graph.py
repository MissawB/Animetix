import logging

from core.ports.graph_persistence_port import GraphPersistencePort
from dependency_injector.wiring import Provide, inject
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from ..containers import Container

logger = logging.getLogger("animetix.graph")


class GraphNeighborsView(APIView):
    """
    API view to retrieve neighbors of a media item in the knowledge graph.
    Available to all authenticated users (costs Berrix per exploration).
    """

    permission_classes = [permissions.IsAuthenticated]

    @inject
    def __init__(
        self,
        graph_manager: GraphPersistencePort = Provide[
            Container.persistence.graph_persistence_port
        ],
        **kwargs,
    ):
        super().__init__(**kwargs)
        self.graph_manager = graph_manager

    def get(self, request):
        # Déduction des Bx (10 Bx pour exploration de graphe profonde)
        from core.domain.services.berrix_economy import FEATURE_BX_COSTS  # noqa: E402

        from animetix.api.billing import deduct_berrix  # noqa: E402

        deduct_berrix(
            request.user,
            FEATURE_BX_COSTS["knowledge_graph"],
            "Exploration du Knowledge Graph",
        )

        item_id = request.query_params.get("id")
        media_type = request.query_params.get("type")
        depth_str = request.query_params.get("depth", "1")

        if not item_id or not media_type:
            return Response(
                {"error": "Query parameters 'id' and 'type' are required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            depth = int(depth_str)
        except ValueError:
            return Response(
                {"error": "'depth' must be an integer."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            data = self.graph_manager.get_neighborhood(item_id, media_type, depth)
            return Response(data)
        except Exception:
            logger.exception("Failed to retrieve graph data")
            return Response(
                {"error": "Failed to retrieve graph data"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


WORLD_MAP_CACHE_KEY = "graph:world_map:v1"


class GraphWorldMapView(APIView):
    """
    Vue macroscopique du Knowledge Graph.
    Expose les communautés sémantiques (Leiden/Louvain) et leurs résumés.

    **Lecture seule.** La carte se génère hors requête (commande
    ``generate_world_map``, exécutée par le job MLOps) : le partitionnement
    enchaîne un appel LLM par communauté et dépassait systématiquement le
    timeout de requête (503 observé en prod), si bien que le cache n'était
    jamais peuplé et que tous les appelants recevaient le 202 « generating ».
    """

    permission_classes = [permissions.AllowAny]

    def get(self, request):
        from django.core.cache import cache

        cached = cache.get(WORLD_MAP_CACHE_KEY)
        if cached is not None:
            return Response(cached)

        # Pas encore générée : le frontend affiche l'état « cartographie en
        # cours » et repolle. On ne génère JAMAIS ici.
        return Response({"status": "generating"}, status=202)


class GraphDebuggerView(APIView):
    """
    Interface avancée pour le GraphHealerService.
    Permet de visualiser et corriger les conflits de lore.
    """

    permission_classes = [permissions.IsAdminUser]

    @inject
    def __init__(self, healer=Provide[Container.core.graph_healer_service], **kwargs):
        super().__init__(**kwargs)
        self.healer = healer

    def get(self, request):
        audit = self.healer.audit_graph_quality()
        return Response(audit)

    def post(self, request):
        action = request.data.get("action")
        media_id = request.data.get("media_id")
        media_type = request.data.get("media_type")

        if action == "cleanup":
            self.healer.check_and_fix_broken_relations()
            return Response(
                {"status": "success", "message": "Global cleanup cycle executed."}
            )

        if action == "merge_duplicates":
            merged = self.healer.merge_duplicate_entities()
            return Response(
                {"status": "success", "message": f"Merged {merged} duplicate entities."}
            )

        # `media_type` est exigé, pas deviné : la clé d'un média est
        # (type, external_id) — côté SQL (`unique_together`) comme côté graphe
        # (`MERGE (m:Media {id, type})`). Les identifiants AniList repartent de
        # zéro pour chaque type, donc guérir « le premier trouvé » pour un id
        # seul reconstruirait le mauvais nœud.
        if action == "heal" and media_id and media_type:
            self.healer.heal_node(media_id, media_type)
            return Response(
                {
                    "status": "success",
                    "message": f"Node {media_type}/{media_id} healed.",
                }
            )

        return Response(
            {"error": "Invalid action, or missing media_id / media_type"}, status=400
        )
