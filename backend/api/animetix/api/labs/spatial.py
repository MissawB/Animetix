"""Spatial-computing labs: image/video to 3D reconstruction."""

import base64

from animetix_project.logging_config import get_logger
from dependency_injector.wiring import Provide, inject  # noqa: E402
from rest_framework import permissions
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from ...containers import Container  # noqa: E402

logger = get_logger("animetix." + __name__)

from core.domain.entities.exceptions import (  # noqa: E402
    EngineWarmingUpError,
    InfrastructureError,
)
from core.domain.services.berrix_economy import FEATURE_BX_COSTS  # noqa: E402

from animetix.api.billing import deduct_berrix, ensure_berrix  # noqa: E402
from animetix.api.engine_errors import engine_unavailable  # noqa: E402
from animetix.api.long_call import long_call  # noqa: E402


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


class DepthEstimationView(APIView):
    """Rend la carte de profondeur monoculaire d'une image.

    Route neuve (2026-09-10). `estimate_depth` existait sur le port et sur les
    deux adaptateurs, mais aucune vue ne l'exposait : le bouton « EST.
    PROFONDEUR » du Spatial Lab postait depuis toujours sur un chemin qui
    n'avait jamais été enregistré. C'est le seul des cinq labos cassés de cet
    audit dont le correctif n'était pas une ligne d'URL.
    """

    permission_classes = [permissions.IsAuthenticated]
    throttle_scope = "gpu"
    throttle_classes = [ScopedRateThrottle]

    @inject
    def __init__(
        self,
        spatial_service=Provide[Container.core.spatial_computing_service],
        **kwargs,
    ):
        super().__init__(**kwargs)
        self.spatial_service = spatial_service

    @long_call
    def post(self, request):
        image_file = request.FILES.get("image")

        if not image_file:
            return Response({"error": "Image file is required."}, status=400)

        # Contrôle AVANT (une lecture, aucune écriture), débit APRÈS : le brain
        # dort par défaut, et une estimation qui n'aboutit pas ne doit rien
        # coûter. Même arbitrage que `Generate3DDataView` juste en dessous.
        cost = FEATURE_BX_COSTS["depth_estimation"]
        ensure_berrix(request.user, cost)

        try:
            image_bytes = image_file.read()
            depth_map = self.spatial_service.estimate_depth(image_bytes)
            # L'encodage reste DANS le `try` : c'est du travail, pas de la
            # facturation. Une forme inattendue doit lever ici, avant le débit.
            encoded = base64.b64encode(depth_map).decode("utf-8")
        except EngineWarmingUpError as exc:
            # Le moteur existe et charge encore son modèle (mesuré : FLUX,
            # ~12 min au premier appel). Dire « indisponible » serait faux.
            logger.warning("Moteur en cours de chargement : %s", exc)
            return Response(
                {
                    "error": "warming_up",
                    "message": (
                        "Le moteur se réveille et charge son modèle. "
                        "Réessayez dans quelques minutes."
                    ),
                },
                status=503,
            )
        except InfrastructureError:
            # Dépendance absente ou endormie, pas un bug applicatif : la page
            # doit pouvoir distinguer les deux (cf. `MangaCleanLabView`).
            logger.warning("Depth estimation unavailable: no serving backend")
            # La clé reste, pour qu'une page puisse brancher dessus ; le
            # `message` est ce que l'utilisateur verra, car `apiClient` le
            # préfère à `error` — sans lui, l'écran toasterait
            # « depth_unavailable » tel quel.
            return Response(
                {
                    "error": "depth_unavailable",
                    "message": (
                        "Estimation de profondeur indisponible : aucun moteur "
                        "de vision ne répond. Réessayez dans un instant."
                    ),
                },
                status=503,
            )
        except Exception:
            logger.exception("Error in DepthEstimationView")
            return Response({"error": "Internal server error"}, status=500)

        # Hors du `try` : un `except Exception` qui l'engloberait avalerait un
        # échec de facturation et rendrait 500 après avoir déjà produit la carte.
        deduct_berrix(request.user, cost, "Spatial: Estimation de profondeur")
        return Response(
            {
                "status": "success",
                "depth_map": f"data:image/png;base64,{encoded}",
            }
        )


class Generate3DDataView(APIView):
    """Génère une scène 3D (PLY) à partir d'une image."""

    permission_classes = [permissions.IsAuthenticated]
    # Même convention que `manga.py` (garde `test_throttles.py`) : cette route
    # appelle un moteur d'inférence et prélève des Bx. Sans limite, le seul
    # garde-fou contre le martèlement était le portefeuille de l'utilisateur.
    throttle_scope = "gpu"
    throttle_classes = [ScopedRateThrottle]

    @inject
    def __init__(
        self,
        spatial_service=Provide[Container.core.spatial_computing_service],
        **kwargs,
    ):
        super().__init__(**kwargs)
        self.spatial_service = spatial_service

    @long_call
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
        except InfrastructureError as exc:
            logger.warning("Image-to-3D sans moteur : %s", exc)
            return engine_unavailable(
                exc,
                code="spatial_unavailable",
                message="Le moteur 3D n'a pas répondu. Rien n'a été débité.",
            )
        except Exception:
            logger.exception("Error in Generate3DDataView")
            return Response({"error": "Internal server error"}, status=500)

        if not isinstance(result, dict) or result.get("status") != "success":
            # Le service avale ses exceptions et rend `{"status": "error"}` :
            # en 200, la page cherchait un résultat qui n'existe pas. 503 avec
            # le message, comme pour une panne levée.
            return Response(
                {
                    "error": "spatial_unavailable",
                    "message": (result or {}).get("message")
                    or "La scène 3D n'a pas pu être produite. Rien n'a été débité.",
                },
                status=503,
            )

        # Hors du `try` : un `except Exception` qui l'engloberait avalerait un
        # échec de facturation et rendrait 500 après avoir déjà produit la scène.
        deduct_berrix(request.user, cost, f"Image-to-3D: {title}")
        return Response(result)


class CinematicReconstructionView(APIView):
    """Génère une séquence de scènes 3D à partir d'une vidéo."""

    permission_classes = [permissions.IsAuthenticated]
    # Même convention que `manga.py` (garde `test_throttles.py`) : cette route
    # appelle un moteur d'inférence et prélève des Bx. Sans limite, le seul
    # garde-fou contre le martèlement était le portefeuille de l'utilisateur.
    throttle_scope = "gpu"
    throttle_classes = [ScopedRateThrottle]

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

    @long_call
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
        except InfrastructureError as exc:
            logger.warning("Cinématique sans moteur : %s", exc)
            return engine_unavailable(
                exc,
                code="cinematic_unavailable",
                message="Le moteur de reconstruction n'a pas répondu. Rien n'a été débité.",
            )
        except Exception:
            logger.exception("Error in CinematicReconstructionView")
            return Response({"error": "Internal server error"}, status=500)

        if not isinstance(result, dict) or result.get("status") != "success":
            # Mesuré en prod le 2026-09-18 : 200 après 240 s avec
            # `{"status": "error"}` — la page attendait des `frames`.
            return Response(
                {
                    "error": "cinematic_unavailable",
                    "message": (result or {}).get("message")
                    or "La reconstruction n'a pas pu être produite. Rien n'a été débité.",
                },
                status=503,
            )

        deduct_berrix(request.user, cost, f"Cinematic 3D Reconstruction: {title}")
        return Response(result)
