"""Manga labs: cleaning, translation and GCP-orchestrated dubbing."""

import base64

from animetix_project.logging_config import get_logger
from dependency_injector.wiring import Provide, inject  # noqa: E402
from django.utils.decorators import method_decorator
from django_ratelimit.decorators import ratelimit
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
from animetix.api.long_call import long_call  # noqa: E402


def _to_raw_base64(image_result) -> str:
    """Normalise le retour d'`inpaint_text_bubbles` en base64 NU.

    Le frontend (`MangaLabPage.tsx`) préfixe lui-même `data:image/png;base64,`
    -- il attend du base64 sans préfixe. Mais la valeur réelle qui arrive ici
    change de forme selon quel adaptateur a répondu : `BrainAPIAdapter` peut
    rendre du base64 déjà nu, `UnifiedInferenceAdapter`/`image_gen_mixin`
    rendent une data URL complète (`data:image/jpeg;base64,...`), et un appel
    plus bas niveau peut encore rendre des `bytes` bruts. `base64.b64encode`
    direct sur une `str` lève un `TypeError` -- c'est ce que cette fonction
    évite.
    """
    if isinstance(image_result, bytes):
        return base64.b64encode(image_result).decode("utf-8")
    if image_result.startswith("data:"):
        return image_result.split(",", 1)[1]
    return image_result


class MangaLabDataView(APIView):
    """Metadata for the Manga Lab tools."""

    permission_classes = [permissions.AllowAny]

    def get(self, request):
        return Response(
            {
                "status": "active",
                "tools": [
                    {
                        "id": "clean",
                        "name": "Manga Cleaner",
                        "description": "Remove text bubbles from manga pages.",
                        "endpoint": "/api/v1/labs/manga-lab/clean/",
                    },
                    {
                        "id": "translate",
                        "name": "Manga Translator",
                        "description": "Translate manga bubbles to target language.",
                        "endpoint": "/api/v1/labs/manga-lab/translate/",
                    },
                    {
                        "id": "voice",
                        "name": "Manga Voice Lab",
                        "description": "Generate voices for manga characters (Dubbing).",
                        "endpoint": "/api/v1/labs/manga-voice/",
                    },
                ],
            }
        )


@method_decorator(
    ratelimit(key="user_or_ip", rate="5/m", method="POST", block=True), name="dispatch"
)
class MangaVoiceLabView(APIView):
    """Doublage : un texte (ou une planche, lue et traduite) dit par une voix.

    La page envoie `text`, `character` et `reference_audio` (un échantillon,
    souvent celui d'une fiche Seiyuu) et attend `audio_data` tout de suite.
    Jusqu'au 2026-09-19 la vue attendait une `image`, déclenchait un Cloud
    Workflow (jamais déployé, API jamais activée) et rendait un `task_id` que
    la page n'interrogeait pas : les deux ne se sont jamais parlé. Désormais,
    synchrone sous l'appel long : le texte fourni, ou la planche lue bulle par
    bulle et traduite (`MangaFlowService.read_page`), puis le clonage vocal
    (XTTS sur le brain) — les briques qui, chacune, marchent en prod.
    """

    permission_classes = [permissions.IsAuthenticated]
    throttle_scope = "gpu"
    throttle_classes = [ScopedRateThrottle]

    @inject
    def __init__(
        self,
        manga_flow_service=Provide[Container.core.manga_flow_service],
        voice_cloning_service=Provide[Container.core.voice_cloning_service],
        **kwargs,
    ):
        super().__init__(**kwargs)
        self.manga_flow_service = manga_flow_service
        self.voice_cloning_service = voice_cloning_service

    @long_call
    def post(self, request):
        text = str(request.data.get("text") or "").strip()
        image_file = request.FILES.get("image")
        reference_audio = request.FILES.get("reference_audio")
        target_lang = str(request.data.get("target_lang") or "French")[:40]

        if not reference_audio:
            return Response({"error": "reference_audio is required"}, status=400)
        if not text and not image_file:
            return Response({"error": "text or image is required"}, status=400)

        cout = FEATURE_BX_COSTS["manga_voice"]
        ensure_berrix(request.user, cout)

        try:
            if not text:
                text = self.manga_flow_service.read_page(image_file.read(), target_lang)
                if not text:
                    return Response({"error": "no_bubbles_detected"}, status=422)
            audio = self.voice_cloning_service.clone(
                reference_audio=reference_audio.read(), target_text=text, pitch=0
            )
        except EngineWarmingUpError as exc:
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
        except InfrastructureError as exc:
            logger.warning("Doublage sans moteur : %s", exc)
            return Response(
                {
                    "error": "manga_voice_unavailable",
                    "message": "Le moteur vocal n'a pas répondu. Rien n'a été débité.",
                },
                status=503,
            )
        except Exception:
            logger.exception("Error in MangaVoiceLabView")
            return Response({"error": "Internal server error"}, status=500)

        encoded = base64.b64encode(audio).decode("utf-8")
        deduct_berrix(request.user, cout, "Manga Voice Lab (Doublage IA)")
        return Response(
            {
                "status": "success",
                "translated_text": text,
                "audio_data": f"data:audio/wav;base64,{encoded}",
            }
        )


class MangaCleanLabView(APIView):
    """Nettoie (inpaint) les bulles de texte d'une planche de manga."""

    permission_classes = [permissions.IsAuthenticated]
    # Même limite que `MangaVoiceLabView` ci-dessous, et pour la même raison :
    # cette route appelle le brain GPU et prélève des Bx. Sans elle, le seul
    # garde-fou contre le martèlement était le portefeuille de l'utilisateur.
    throttle_scope = "gpu"
    throttle_classes = [ScopedRateThrottle]

    @inject
    def __init__(
        self,
        manga_flow_service=Provide[Container.core.manga_flow_service],
        **kwargs,
    ):
        super().__init__(**kwargs)
        self.manga_flow_service = manga_flow_service

    @long_call
    def post(self, request):
        image_file = request.FILES.get("image")

        if not image_file:
            return Response({"error": "Image file is required."}, status=400)

        cost = FEATURE_BX_COSTS["manga_clean"]
        # Même règle que MangaTranslateLabView (voir ses commentaires) :
        # contrôle AVANT (lecture seule), débit APRÈS le travail --
        # `inpaint_text_bubbles` n'est servi que par le brain GPU / un
        # adaptateur local coûteux à invoquer pour rien.
        ensure_berrix(request.user, cost)

        try:
            image_bytes = image_file.read()
            # OCR puis inpainting des boîtes reconnues (texte vide). Avant le
            # 2026-09-18 : inpainting sur une liste VIDE, donc masque noir —
            # rien d'effacé, l'image rendue en pire, 20 Bx prélevés (mesuré en
            # prod). Aucune bulle reconnue = on le dit, on ne débite pas.
            cleaned = self.manga_flow_service.clean_manga_page(image_bytes)
            if cleaned is None:
                return Response({"error": "no_bubbles_detected"}, status=422)
            # L'encodage se fait ENCORE dans le `try` : c'est du travail, pas
            # de la facturation -- une forme inattendue (ni bytes ni str) doit
            # lever ICI, avant tout débit, pas après (voir MangaTranslateLabView).
            b64_img = _to_raw_base64(cleaned)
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
            # Même distinction que MangaTranslateLabView : dépendance absente,
            # pas un bug applicatif.
            logger.warning("Manga cleaning unavailable: no serving backend")
            return Response({"error": "cleaning_unavailable"}, status=503)
        except Exception:
            logger.exception("Error in MangaCleanLabView")
            return Response({"error": "Internal server error"}, status=500)

        # Hors du `try` : voir MangaTranslateLabView.
        deduct_berrix(request.user, cost, "Manga Cleaner (Planche)")
        return Response({"status": "success", "image": b64_img})


class MangaTranslateLabView(APIView):
    """Traduit les bulles de texte d'une planche de manga."""

    permission_classes = [permissions.IsAuthenticated]
    # Même limite que `MangaVoiceLabView` ci-dessous, et pour la même raison :
    # cette route appelle le brain GPU et prélève des Bx. Sans elle, le seul
    # garde-fou contre le martèlement était le portefeuille de l'utilisateur.
    throttle_scope = "gpu"
    throttle_classes = [ScopedRateThrottle]

    @inject
    def __init__(
        self,
        manga_flow_service=Provide[Container.core.manga_flow_service],
        **kwargs,
    ):
        super().__init__(**kwargs)
        self.manga_flow_service = manga_flow_service

    @long_call
    def post(self, request):
        image_file = request.FILES.get("image")
        target_lang = request.data.get("target_lang", "French")

        if not image_file:
            return Response({"error": "Image file is required."}, status=400)

        cost = FEATURE_BX_COSTS["manga_translate"]
        # Contrôle AVANT (une lecture, aucune écriture) pour refuser tout de
        # suite une demande impayable ; débit APRÈS, une fois l'image produite.
        # `translate_manga_page` n'est servi que par le brain GPU : son absence
        # est fréquente, et facturer cet échec ferait payer une panne.
        ensure_berrix(request.user, cost)

        try:
            image_bytes = image_file.read()
            # bytes OU str selon l'adaptateur qui a répondu -- voir _to_raw_base64.
            translated_result = self.manga_flow_service.translate_manga_page(
                image_bytes, target_lang
            )
            if translated_result is None:
                # Aucune bulle lisible : rien à traduire, rien débité.
                return Response({"error": "no_bubbles_detected"}, status=422)
            # Encoder AVANT de débiter : si `translated_result` n'est ni bytes
            # ni str, `_to_raw_base64` lève ici -- dans le `try`, avant tout
            # débit -- au lieu de facturer 20 Bx pour un 500. C'est le même
            # défaut que le débit-avant-travail que cette branche corrige :
            # ne pas le réintroduire dans la fenêtre encodage/facturation.
            b64_img = _to_raw_base64(translated_result)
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
            # La capacité `translate_manga_page` n'est servie que par le brain
            # GPU. Son absence n'est pas un bug de l'application : c'est une
            # dépendance qui n'est pas là, et l'écran doit pouvoir le DIRE
            # plutôt que d'afficher une erreur qui accuse la mauvaise cause.
            # D'où un code distinct du 500 générique.
            logger.warning("Manga translation unavailable: no serving backend")
            return Response({"error": "translation_unavailable"}, status=503)
        except Exception:
            logger.exception("Error in MangaTranslateLabView")
            return Response({"error": "Internal server error"}, status=500)

        # Hors du `try` : un `except Exception` qui l'engloberait avalerait un
        # échec de facturation et rendrait 500 après avoir déjà produit l'image.
        deduct_berrix(request.user, cost, f"Manga Translator: {target_lang}")
        return Response({"status": "success", "image": b64_img})
