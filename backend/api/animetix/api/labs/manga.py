"""Manga labs: cleaning, translation and GCP-orchestrated dubbing."""

import base64

from adapters.inference.workflows_client import GCPWorkflowsClient
from animetix_project.logging_config import get_logger
from dependency_injector.wiring import Provide, inject  # noqa: E402
from django.conf import settings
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

from animetix.api.billing import (  # noqa: E402
    deduct_berrix,
    ensure_berrix,
    marqueur_tache,
)  # noqa: E402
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


PIPELINE_ABSENT = (
    "Le doublage n'est pas encore déployé sur ce serveur : le pipeline "
    "(Cloud Workflow) n'existe pas. Rien n'a été débité."
)


def _pipeline_absent(exc: Exception) -> bool:
    """Le Workflow n'existe pas ou son API est désactivée (403 SERVICE_DISABLED,
    404) : distinct d'une panne passagère du déclenchement."""
    try:
        from google.api_core import exceptions as gexc
    except ImportError:  # pragma: no cover - dépendance absente hors prod
        return False
    return isinstance(exc, (gexc.PermissionDenied, gexc.NotFound))


@method_decorator(
    ratelimit(key="user_or_ip", rate="5/m", method="POST", block=True), name="dispatch"
)
class MangaVoiceLabView(APIView):
    """Traduction de manga + synthèse vocale orchestrée via GCP Workflows."""

    permission_classes = [permissions.IsAuthenticated]
    throttle_scope = "gpu"
    throttle_classes = [ScopedRateThrottle]

    def post(self, request):
        import uuid  # noqa: E402

        from django.core.cache import cache  # noqa: E402

        image = request.data.get("image")
        reference_audio = request.data.get("reference_audio")
        target_lang = request.data.get("target_lang", "French")

        if not image or not reference_audio:
            return Response(
                {"error": "Missing image or reference_audio in payload"}, status=400
            )

        # Le point de facturation d'une tâche ASYNCHRONE est son ACCEPTATION,
        # pas l'appel de la vue. Ici le service rendu est « le workflow est
        # lancé et son polling est en file » -- c'est ce que le 202 promet, et
        # c'est la seule chose que cette vue puisse garantir.
        #
        # Débiter ici facturait 200 Bx sur un `trigger_pipeline` qui échoue :
        # l'utilisateur payait le prix fort pour un 500, sans rien recevoir.
        # Même arbitrage que `archetypist`, et même forme que `audio.py` :
        # `ensure_berrix` refuse tôt (DRF rend `PaymentRequired` en 402), donc
        # on n'appelle pas GCP pour quelqu'un qui ne peut pas payer, et le
        # débit n'a lieu qu'une fois la tâche acceptée.
        cout = FEATURE_BX_COSTS["manga_voice"]
        ensure_berrix(request.user, cout)

        task_id = str(uuid.uuid4())
        filename = f"manga_voice_{task_id}.wav"

        # Initialisation du cache
        cache.set(
            f"task_result:{task_id}",
            {"ready": False, "status": "pending"},
            timeout=3600,
        )

        is_prod = getattr(settings, "IS_PRODUCTION", False)
        if is_prod:
            try:
                client = GCPWorkflowsClient()
                execution_name = client.trigger_pipeline(
                    image, reference_audio, target_lang, filename
                )

                # Cloud Task pour le polling
                client.enqueue_polling_task(execution_name, task_id)
                # La tâche est acceptée : workflow déclenché ET polling en
                # file. C'est ici, et pas avant, que les 200 Bx sont dus.
                # La description porte le `task_id` : c'est le SEUL ancrage
                # qui permette au rappel de polling de retrouver qui a paye
                # quoi, s'il faut rembourser un workflow accepte puis echoue
                # (`refund_task_charge`). En base, donc durable -- pas dans le
                # cache, qui est `LocMemCache` hors production.
                deduct_berrix(
                    request.user,
                    cout,
                    f"Manga Voice Lab (Doublage IA) {marqueur_tache(task_id)}",
                )
                return Response({"task_id": task_id}, status=202)
            except Exception as e:
                cache.set(
                    f"task_result:{task_id}",
                    {"ready": True, "status": "failed", "error": str(e)},
                    timeout=3600,
                )
                if _pipeline_absent(e):
                    # Mesuré en prod le 2026-09-18 : l'API Workflow Executions
                    # n'a jamais été activée, le workflow jamais déployé. Ce
                    # n'est pas une panne passagère, la vue le dit.
                    logger.warning("Manga Voice : pipeline non déployé (%s)", e)
                    return Response(
                        {
                            "error": "manga_voice_unavailable",
                            "message": PIPELINE_ABSENT,
                        },
                        status=503,
                    )
                logger.exception("Failed to start workflow")
                return Response({"error": "Failed to start workflow"}, status=500)
        else:
            # Fallback local dev synchrone simulé
            cache.set(
                f"task_result:{task_id}",
                {
                    "ready": True,
                    "status": "success",
                    "result": {
                        "translated_text": "[Local Dev Fallback] Traduction simulée.",
                        "audio_url": f"http://localhost:8000/media/mock_{filename}",
                    },
                },
                timeout=3600,
            )
            # AUCUN débit ici, et c'est volontaire. Ce repli ne rend pas un
            # service : il rend « [Local Dev Fallback] Traduction simulée. »
            # et une URL factice. Facturer 200 Bx une chaîne de caractères
            # constante serait pire que le défaut qu'on vient de corriger.
            #
            # Ma première version débitait, au nom de la symétrie avec la prod.
            # Mauvais raisonnement : ce qui doit être symétrique, c'est « on
            # paie quand on reçoit quelque chose », pas le nombre d'appels à
            # `deduct_berrix`. Le garde qui l'a dit est
            # `test_le_repli_de_developpement_ne_facture_rien`.
            return Response({"task_id": task_id}, status=202)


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
