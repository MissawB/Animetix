"""Disponibilité STATIQUE des labos lourds : quelle capacité du port chaque
lab exige, et si un moteur configuré la porte. Aucun modèle n'est chargé
ici — un modèle qui plante au chargement est dit par le 503 de la vue
correspondante, pas prédit par celle-ci.

Les ids sont ceux, RÉELS, de `frontend/src/pages/labs/labHubData.ts` (voir
`test_every_heavy_hub_entry_declares_its_capabilities`), et les capacités
sont celles des services que chaque vue de lab appelle effectivement — pas
devinées depuis le nom du lab.
"""

from dependency_injector.wiring import Provide, inject
from django.core.cache import cache
from rest_framework import permissions
from rest_framework.response import Response
from rest_framework.views import APIView

from ...containers import Container

__all__ = ["LabsAvailabilityView", "LAB_REQUIREMENTS"]

LAB_REQUIREMENTS = {
    "manga": (
        "detect_objects",  # les bulles (OwlV2) : le nettoyage
        "process_manga_page",  # l'OCR : la traduction
        # Plus d'`inpaint_text_bubbles` : depuis le 2026-09-19 les bulles sont
        # blanchies par `bubble_cleaner` (PIL), et l'inpainting par masque ne
        # se charge plus depuis FLUX.2 [klein] (mesuré le 2026-09-24).
    ),  # MangaCleanLabView / MangaTranslateLabView
    "manga-voice": (
        "clone_voice",
    ),  # un texte dit par une voix ; la planche lue = OCR en plus
    "audio": ("clone_voice",),  # Audio Lab = clonage vocal (labs/voice-cloning/)
    "voice-lab": ("clone_voice",),
    "soundscape": ("generate_soundscape",),
    "speech-to-speech": ("speech_to_speech",),
    "spatial": ("estimate_depth", "generate_3d_scene"),  # spatial_computing_service
    "cinematic": (
        "estimate_depth",
        "generate_3d_scene",
    ),  # cinematic_volumetric_reconstruction_service
    "video": ("transform_video_to_anime",),  # VideoFateZeroLabView
}


CACHE_KEY = "labs:availability:v1"
CACHE_TTL_SECONDS = 300


class LabsAvailabilityView(APIView):
    """Source unique lue par le hub et par chaque page de lab lourd pour
    savoir si elle peut s'afficher en état « disponible ». Publique et
    gratuite : aucun Bx prélevé, donc hors du throttle qui protège les
    routes facturées.
    """

    permission_classes = [permissions.AllowAny]
    throttle_classes: list = []

    @inject
    def __init__(
        self,
        inference_engine=Provide[Container.inference.inference_engine],
        **kwargs,
    ):
        super().__init__(**kwargs)
        self.inference_engine = inference_engine

    def get(self, request):
        cached = cache.get(CACHE_KEY)
        if cached is not None:
            return Response(cached)

        out = {}
        for lab, needs in LAB_REQUIREMENTS.items():
            missing = [n for n in needs if not self.inference_engine.capable_of(n)]
            out[lab] = {
                "available": not missing,
                "reason": (
                    None if not missing else f"aucun moteur configure pour {missing[0]}"
                ),
            }

        cache.set(CACHE_KEY, out, CACHE_TTL_SECONDS)
        return Response(out)
