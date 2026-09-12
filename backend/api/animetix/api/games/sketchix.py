"""Sketchix — noter un dessin, et exposer la configuration des salons.

Contrôles avant tout appel GPU (dont le mode et le style du salon : un style
non calibré ou le mode gratuit sont refusés en 409 avant même la fenêtre, le
quota et le solde), inférence, puis débit UNIQUEMENT si la note est produite
(divergence assumée avec Vision Quest : un échec du brain en pleine manche ne
doit pas coûter de Bx). La vue n'écrit JAMAIS le document salon : elle pose
la note dans la clé de statut du joueur et demande au salon de se rediffuser
(`refresh_state`)."""

import base64
import io
import time

from animetix_project.logging_config import get_logger
from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from core.domain.services import sketchix_room as sr
from core.domain.services.berrix_economy import FEATURE_BX_COSTS
from core.domain.services.sketchix_scoring import (
    TARGETS,
    calibrated_styles,
    is_calibrated,
)
from core.ports.usage_port import UsagePort
from dependency_injector.wiring import Provide, inject
from django.core.cache import cache
from django.core.files.storage import default_storage
from PIL import Image
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from animetix.api.billing import PaymentRequired, deduct_berrix
from animetix.api.throttles import scoped_on_top_of_defaults

from ...containers import Container
from ...models import GameplaySession, Profile, SketchixSubject
from .base import CpuGameAPIView

logger = get_logger("animetix." + __name__)

# `api/games/__init__.py` fait `from .sketchix import *` : sans `__all__`, `now`
# et les constantes fuiraient dans le namespace `api_views`.
__all__ = ["SketchixConfigView", "SketchixScoreView"]

MAX_IMAGE_BYTES = 300_000
MAX_SIDE = 512
REF_CACHE_TTL = 3600


def now() -> float:
    return time.time()


def read_storage(name: str) -> bytes:
    """Octets d'un fichier du storage (planche manga : `subject["image_ref"]`).
    Le consumer n'expose pas `default_storage` au sujet ; c'est la vue qui lit."""
    with default_storage.open(name, "rb") as f:
        return f.read()


def decode_drawing(image_field) -> bytes:
    """Data-URL ou base64 nu → octets PNG validés (taille, format, dimensions)."""
    if not isinstance(image_field, str) or not image_field:
        raise ValueError("image manquante")
    if image_field.startswith("data:") and "," not in image_field:
        raise ValueError("data-URL invalide")
    payload = (
        image_field.split(",", 1)[1] if image_field.startswith("data:") else image_field
    )
    try:
        raw = base64.b64decode(payload, validate=True)
    except Exception as e:
        raise ValueError("base64 invalide") from e
    if len(raw) > MAX_IMAGE_BYTES:
        raise ValueError("image trop lourde")
    try:
        img = Image.open(io.BytesIO(raw))
        img.verify()
        img = Image.open(io.BytesIO(raw))
    except Exception as e:
        raise ValueError("PNG illisible") from e
    if img.format != "PNG" or max(img.size) > MAX_SIDE:
        raise ValueError("PNG 512x512 maximum attendu")
    return raw


class SketchixScoreView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    # Une passe GPU par manche et par joueur, 5 manches par partie : `gpu`
    # (30/h) laisse jouer plusieurs parties et coupe un script.
    throttle_scope = "gpu"
    throttle_classes = scoped_on_top_of_defaults()

    @inject
    def post(
        self,
        request,
        scoring=Provide[Container.core.sketchix_scoring_service],
        usage_port: UsagePort = Provide[Container.infrastructure.usage_port],
    ):
        code = str(request.data.get("room_code") or "").upper()[:8]
        cid = str(request.data.get("cid") or "")[:64]
        room = cache.get(sr.room_key(code)) if code else None
        if not room:
            return Response(
                {"error": "Salon introuvable."}, status=status.HTTP_404_NOT_FOUND
            )
        player = room["players"].get(cid)
        if not player or player.get("user_id") != request.user.id:
            return Response(
                {"error": "Ce joueur n'est pas toi."}, status=status.HTTP_403_FORBIDDEN
            )
        # Mode et style AVANT la fenêtre, l'image, le quota et le solde : un
        # salon en mode gratuit ou sur un style sans bornes mesurées n'a
        # aucune note IA à produire, donc aucun coût à engager. Un salon v1
        # encore en cache (sans `settings`) vaut `character` en mode `ai`.
        settings_ = room.get("settings") or {}
        style = settings_.get("style", "character")
        if settings_.get("mode", "ai") != "ai":
            return Response(
                {"error": "Mode gratuit : pas de note IA."},
                status=status.HTTP_409_CONFLICT,
            )
        if not is_calibrated(style):
            return Response(
                {"error": "Style non calibré pour la note IA."},
                status=status.HTTP_409_CONFLICT,
            )
        target = TARGETS[style]
        t = now()
        if not sr.accepts_submission(room, t):
            return Response(
                {"error": "Hors de la fenêtre de soumission."},
                status=status.HTTP_409_CONFLICT,
            )
        rnd = room["round"]
        # L'époque (numéro de partie dans ce salon) fait partie de la clé : une
        # note de la partie précédente ne doit jamais valoir « déjà noté ».
        skey = sr.status_key(code, sr.epoch_of(room), rnd["index"], cid)
        existing = cache.get(skey)
        if existing and existing.get("status") == "scored":
            return Response(
                {"error": "Dessin déjà noté."}, status=status.HTTP_409_CONFLICT
            )
        try:
            png = decode_drawing(request.data.get("image"))
        except ValueError as e:
            return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

        tier = getattr(request, "user_tier", "free")
        if not usage_port.check_quota(request.user.id, tier):
            return Response(
                {"error": "Quota IA journalier atteint."},
                status=status.HTTP_403_FORBIDDEN,
            )
        cost = FEATURE_BX_COSTS["sketchix_score"]
        balance = (
            Profile.objects.filter(user=request.user)
            .values_list("wallet_balance", flat=True)
            .first()
            or 0
        )
        if balance < cost:
            return Response(
                {"error": "Solde Bx insuffisant."},
                status=status.HTTP_402_PAYMENT_REQUIRED,
            )

        # Slot EN VOL avant l'inférence : un brain froid (L4 scale-to-zero)
        # dépasse parfois les 20 s de `scoring` ; sans ce marqueur le salon
        # clôturait la manche et la note revenue ensuite était facturée sans
        # jamais compter. `advance_clock` retient la manche tant qu'un slot
        # est en vol, jusqu'au plafond dur.
        cache.set(
            skey,
            {
                "status": "pending",
                "inflight_since": t,
                "score": None,
                "raw": None,
                "recognized_rank": None,
            },
            sr.ROOM_TTL,
        )
        subject = rnd["subject"]
        # Clé par style : un vecteur CCIP de `character:42` ne doit jamais
        # servir de référence CLIP à `poster:42`.
        ref_key = f"sketchix_ref_{style}_{subject['external_id']}"
        try:
            reference = cache.get(ref_key)
            if not reference:
                if subject.get("image_ref"):
                    # Planche manga : pas d'URL publique, le sujet porte le
                    # nom du fichier storage (Tâche 6).
                    reference = scoring.reference_vector(
                        style,
                        subject["external_id"],
                        image_bytes=read_storage(subject["image_ref"]),
                    )
                else:
                    # Hardcore : `image` est la data-URL filtrée montrée au
                    # joueur, `original_image` l'URL de l'original — la
                    # référence est TOUJOURS l'original, jamais la data-URL.
                    reference = scoring.reference_vector(
                        style,
                        subject["external_id"],
                        image_url=subject.get("original_image") or subject["image"],
                    )
                cache.set(ref_key, reference, REF_CACHE_TTL)
            result = scoring.score_drawing(
                style, png, reference, subject["external_id"]
            )
        except Exception as e:
            logger.warning(f"Sketchix : notation impossible ({e})")
            self._mark_failed(skey)
            self._refresh(code)
            return Response(
                {"error": "L'IA est indisponible, dessin non noté."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        # Le brain a répondu : la manche est-elle encore ouverte ? Plafond dur
        # atteint, manche suivante lancée, retour au salon — dans tous ces cas
        # la note n'aurait nulle part où compter : on ne prélève rien.
        epoch = sr.epoch_of(room)
        room = cache.get(sr.room_key(code))
        if not (
            room
            and room["state"] in ("drawing", "scoring")
            and sr.epoch_of(room) == epoch
            and (room.get("round") or {}).get("index") == rnd["index"]
        ):
            self._mark_failed(skey)
            self._refresh(code)
            return Response(
                {"error": "Manche terminée, aucun Bx prélevé."},
                status=status.HTTP_409_CONFLICT,
            )

        try:
            deduct_berrix(
                request.user,
                cost,
                f"Sketchix — note {target.encoder.upper()} ({subject['title']})",
            )
        except PaymentRequired:
            # Le solde s'est vidé entre le contrôle ci-dessus et le débit
            # (course rare, concurrence) : aucun Bx prélevé, mais le brain a
            # déjà tourné — la manche ne doit pas rester bloquée en `pending`.
            self._mark_failed(skey)
            self._refresh(code)
            raise

        # À partir d'ici le Bx est prélevé : la note DOIT être posée. Le
        # journal d'usage et l'historique de partie sont secondaires — leur
        # panne ne doit jamais retransformer une note gagnée et payée en 500.
        payload = {
            "score": result.score,
            "raw": result.raw,
            "recognized_rank": result.recognized_rank,
        }
        cache.set(skey, {"status": "scored", **payload}, sr.ROOM_TTL)
        try:
            usage_port.log_usage(
                engine=f"{target.encoder}:sketchix", units=1, user_id=request.user.id
            )
        except Exception as e:
            logger.warning(f"Sketchix : journalisation impossible ({e})")
        try:
            GameplaySession.objects.create(
                user=request.user,
                game_mode="sketchix",
                media_type=target.media_type or "MangaPanel",
                target_item=subject["title"],
                history=[payload],
                was_won=result.score >= 50,
            )
        except Exception as e:
            logger.warning(f"Sketchix : journalisation impossible ({e})")
        self._refresh(code)
        return Response(payload)

    @staticmethod
    def _mark_failed(skey: str) -> None:
        """Statut terminal sans note : la manche ne doit pas attendre ce slot."""
        cache.set(
            skey,
            {"status": "failed", "score": None, "raw": None, "recognized_rank": None},
            sr.ROOM_TTL,
        )

    @staticmethod
    def _refresh(code: str) -> None:
        layer = get_channel_layer()
        if layer is None:
            return
        try:
            async_to_sync(layer.group_send)(
                sr.group_name(code), {"type": "refresh_state"}
            )
        except (
            Exception
        ) as e:  # la note est posée ; la diffusion suivra au prochain tick
            logger.warning(f"Sketchix : refresh_state non envoyé ({e})")


class SketchixConfigView(CpuGameAPIView):
    """Ce que la page d'avant-partie doit savoir avant de créer un salon :
    les styles, les modes, et lesquels des styles ont des bornes mesurées
    (`ai_styles`) — les autres sont grisés pour la note IA avec la même
    phrase que le 409 de la vue de score. Aucun GPU, aucun Bx : anonyme."""

    def get(self, request):
        # Seuls les styles qui ont du CONTENU sont proposés : `character` et
        # `poster` viennent du catalogue, toujours là ; `manga` n'existe que
        # si l'ingestion MangaZero a peuplé `SketchixSubject` — sinon le
        # bouton « Mangaka » mènerait à un salon qui ne peut lancer aucune
        # manche. `ai_styles` reste un sous-ensemble de `styles`.
        styles = [
            s
            for s in sr.STYLES
            if s != "manga" or SketchixSubject.objects.filter(kind="manga").exists()
        ]
        return Response(
            {
                "styles": styles,
                "ai_styles": [s for s in calibrated_styles() if s in styles],
                "modes": list(sr.MODES),
            }
        )
