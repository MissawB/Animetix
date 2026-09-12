"""Outils d'exploitation des labos, réservés aux admins."""

from dependency_injector.wiring import Provide, inject
from rest_framework import permissions
from rest_framework.response import Response
from rest_framework.views import APIView

from ...containers import Container

__all__ = ["GpuBudgetView", "ReleaseModelsView"]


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


def _find_gpu_budget(engine):
    """Le bail du PREMIER adaptateur de la chaîne qui en porte un.

    Le moteur injecté est normalement un `FallbackInferenceAdapter` dont
    `.adapters` liste les adaptateurs concrets ; seul `UnifiedInferenceAdapter`
    porte un vrai `GpuBudget`, en tête quand l'inférence locale est active.
    Un moteur qui n'est pas une chaîne (override direct) est inspecté lui-même.
    """
    for adapter in getattr(engine, "adapters", None) or [engine]:
        budget = getattr(adapter, "gpu_budget", None)
        if budget is not None:
            return budget
    return None


class GpuBudgetView(APIView):
    """Lit le journal du bail VRAM (`GpuBudget`) : résidents et événements.

    Lecture seule, sans effet sur les modèles : c'est ce que la sonde
    `scripts/probe/labs_e2e.py` joint à son rapport pour montrer ce que le bail
    a chargé et évincé pendant la campagne. Sans CUDA, ou en prod (la chaîne
    `[brain_api, google_genai]` ne porte aucun bail), les listes sont vides.
    Admin seulement : le journal nomme les modèles servis et leurs horaires.
    """

    permission_classes = [permissions.IsAdminUser]

    @inject
    def __init__(
        self, inference_engine=Provide[Container.inference.inference_engine], **kwargs
    ):
        super().__init__(**kwargs)
        self.inference_engine = inference_engine

    def get(self, request):
        budget = _find_gpu_budget(self.inference_engine)
        residents = list(budget.residents()) if budget is not None else []
        journal = list(budget.journal) if budget is not None else []
        return Response(
            {
                "residents": residents,
                "journal": journal,
                "vram_free_mb": _vram_free_mb(),
            }
        )
