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
    Ne libère que la CHAÎNE LOCALE (Unified, LocalText, CompactReasoning) :
    en prod la chaîne est `[brain_api, google_genai]`, aucun des deux ne porte
    de modèle en processus, et l'endpoint rend `{}` — le brain distant n'a pas
    de route de libération. Admin seulement : décharger un modèle coûte son
    rechargement au prochain appel de tout le monde, et une requête en vol sur
    le même moteur peut voir son modèle disparaître entre deux lignes.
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
