"""Spatial-computing labs: image/video to 3D reconstruction."""

from animetix_project.logging_config import get_logger
from dependency_injector.wiring import Provide, inject  # noqa: E402
from rest_framework import permissions
from rest_framework.response import Response
from rest_framework.views import APIView

from ...containers import Container  # noqa: E402

logger = get_logger("animetix." + __name__)

from core.domain.services.berrix_economy import FEATURE_BX_COSTS  # noqa: E402

from animetix.api.billing import deduct_berrix, ensure_berrix  # noqa: E402


class SpatialLabDataView(APIView):
    """Métadonnées pour les outils de Calcul Spatial."""

    permission_classes = [permissions.AllowAny]

    def get(self, request):
        return Response(
            {
                "status": "active",
                "tools": [
                    {
                        "id": "generate-3d",
                        "name": "Image-to-3D",
                        "description": "Generate a navigable 3D scene from a single image (Gaussian Splatting).",
                        "endpoint": "/api/v1/labs/spatial/generate-3d/",
                    },
                    {
                        "id": "cinematic",
                        "name": "Cinematic Reconstruction",
                        "description": "Reconstruct dynamic volumetric 3D scenes from video clips.",
                        "endpoint": "/api/v1/labs/spatial/cinematic/",
                    },
                ],
            }
        )


class Generate3DDataView(APIView):
    """Génère une scène 3D (PLY) à partir d'une image."""

    permission_classes = [permissions.IsAuthenticated]

    @inject
    def __init__(
        self,
        spatial_service=Provide[Container.core.spatial_computing_service],
        **kwargs,
    ):
        super().__init__(**kwargs)
        self.spatial_service = spatial_service

    def post(self, request):
        image_file = request.FILES.get("image")
        title = request.data.get("title", "Poster 3D")

        if not image_file:
            return Response({"error": "Image file is required."}, status=400)

        # Contrôle AVANT (une lecture, aucune écriture), débit APRÈS. 150 Bx est
        # le deuxième plus gros tarif du catalogue : ni une panne du moteur, ni
        # un `{"status": "error"}` (que ce service rend sans lever) ne doivent
        # être facturés.
        cost = FEATURE_BX_COSTS["image_to_3d"]
        ensure_berrix(request.user, cost)

        try:
            image_bytes = image_file.read()
            result = self.spatial_service.reconstruct_3d_scene(image_bytes, title)
        except Exception:
            logger.exception("Error in Generate3DDataView")
            return Response({"error": "Internal server error"}, status=500)

        if not isinstance(result, dict) or result.get("status") != "success":
            return Response(result)

        # Hors du `try` : un `except Exception` qui l'engloberait avalerait un
        # échec de facturation et rendrait 500 après avoir déjà produit la scène.
        deduct_berrix(request.user, cost, f"Image-to-3D: {title}")
        return Response(result)


class CinematicReconstructionView(APIView):
    """Génère une séquence de scènes 3D à partir d'une vidéo."""

    permission_classes = [permissions.IsAuthenticated]

    @inject
    def __init__(
        self,
        cinematic_service=Provide[
            Container.core.cinematic_volumetric_reconstruction_service
        ],
        **kwargs,
    ):
        super().__init__(**kwargs)
        self.cinematic_service = cinematic_service

    def post(self, request):
        video_file = request.FILES.get("video")
        title = request.data.get("title", "Cinematic 3D")

        if not video_file:
            return Response({"error": "Video file is required."}, status=400)

        # Contrôle AVANT, débit APRÈS. 500 Bx est le plus gros tarif du
        # catalogue, et ce service avale ses propres exceptions pour rendre
        # `{"status": "error"}` : facturer avant le travail garantissait de
        # faire payer le plein tarif pour une reconstruction ratée.
        cost = FEATURE_BX_COSTS["cinematic_3d"]
        ensure_berrix(request.user, cost)

        try:
            video_bytes = video_file.read()
            result = self.cinematic_service.reconstruct_dynamic_cinematic_scene(
                video_bytes, title
            )
        except Exception:
            logger.exception("Error in CinematicReconstructionView")
            return Response({"error": "Internal server error"}, status=500)

        if not isinstance(result, dict) or result.get("status") != "success":
            return Response(result)

        deduct_berrix(request.user, cost, f"Cinematic 3D Reconstruction: {title}")
        return Response(result)
