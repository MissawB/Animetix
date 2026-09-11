"""Outils d'exploitation des labos, réservés aux admins."""

from dependency_injector.wiring import Provide, inject
from rest_framework import permissions
from rest_framework.response import Response
from rest_framework.views import APIView

from ...containers import Container

__all__ = ["ReleaseModelsView"]


def _vram_free_mb():
    try:
        import torch

        if not torch.cuda.is_available():
            return None
        free, _total = torch.cuda.mem_get_info()
        return int(free / (1024 * 1024))
    except Exception:
        return None


class ReleaseModelsView(APIView):
    """Décharge les modèles chargés par les mixins d'inférence.

    Sur un GPU de 8 Go (poste de dev) les capacités lourdes ne cohabitent pas ;
    la sonde `scripts/probe/labs_e2e.py` appelle cet endpoint entre deux labs.
    Utile aussi sur le L4 sous pression mémoire. Admin seulement : décharger
    un modèle coûte son rechargement au prochain appel de tout le monde.
    """

    permission_classes = [permissions.IsAdminUser]

    @inject
    def __init__(
        self, inference_engine=Provide[Container.inference.inference_engine], **kwargs
    ):
        super().__init__(**kwargs)
        self.inference_engine = inference_engine

    def post(self, request):
        released = self.inference_engine.release_models()
        return Response({"released": released, "vram_free_mb": _vram_free_mb()})
