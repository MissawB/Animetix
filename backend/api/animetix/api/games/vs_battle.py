import logging

from core.domain.services.berrix_economy import FEATURE_BX_COSTS
from dependency_injector.wiring import Provide, inject
from django.db.models import Count
from django.utils.decorators import method_decorator
from django_ratelimit.decorators import ratelimit
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from animetix.api.billing import deduct_berrix, ensure_berrix
from animetix.api.long_call import long_call

from ...containers import Container
from ...models import MediaItem, VsBattle
from ...serializers import VsBattleResultSerializer, VsBattleSerializer

logger = logging.getLogger(__name__)


@api_view(["GET"])
@permission_classes([AllowAny])
def list_vs_battles(request):
    """Liste les combats publics récents pour l'Arène."""
    battles = (
        VsBattle.objects.filter(is_public=True)
        .annotate(likes_count=Count("likes"))
        .select_related("creator")
        .prefetch_related("likes")
        .order_by("-created_at")[:20]
    )
    serializer = VsBattleSerializer(battles, many=True, context={"request": request})
    return Response(serializer.data)


@api_view(["GET"])
@permission_classes([AllowAny])
def list_vs_characters(request):
    """Personnages sélectionnables (nom, franchise, image) pour l'Arène.

    Sert la galerie de sélection : le front filtre par nom ou par franchise.
    Trié par popularité réelle (``metadata.favourites``) car la colonne
    ``popularity`` n'est pas renseignée pour les personnages — sinon les
    personnages emblématiques (Goku, etc.) seraient hors de la sélection.
    """
    from django.db.models import F, IntegerField
    from django.db.models.fields.json import KeyTextTransform, KeyTransform
    from django.db.models.functions import Cast

    # `favourites` is nested at metadata -> popularity -> favourites.
    fav = Cast(
        KeyTextTransform("favourites", KeyTransform("popularity", "metadata")),
        IntegerField(),
    )
    base = (
        MediaItem.objects.filter(media_type="Character")
        .exclude(image_url__isnull=True)
        .exclude(image_url="")
        .annotate(fav=fav)
        .order_by(F("fav").desc(nulls_last=True))
    )

    # Once the roster has been precomputed (`precompute_vsbattle_sheets`), only
    # tagged characters — those with a VS Battles sheet, wiki or synthetic — are
    # offered. Until then, fall back to the most popular so the roster still works.
    tagged = base.filter(metadata__vsbattle__in_roster=True)
    qs = tagged if tagged.exists() else base[:2000]

    characters = [
        {
            "name": m.title,
            "franchise": (m.metadata or {}).get("origin") or "",
            "image": m.image_url,
            "source": ((m.metadata or {}).get("vsbattle") or {}).get("source")
            or "wiki",
        }
        for m in qs
    ]
    return Response({"characters": characters})


class VsBattleRunView(APIView):
    """
    Exécute un combat entre deux personnages et l'enregistre.
    Sécurisé par authentification, rate-limit et quotas.

    Appel long (`@long_call`) : deux fiches, deux plaidoiries et un verdict au
    27B, plus un réveil du brain, dépassent la coupure du domaine — le joueur
    lisait « Erreur 524 » (prod 2026-10-02 : 174 s pour un combat).
    """

    permission_classes = [IsAuthenticated]

    @extend_schema(responses=VsBattleResultSerializer)
    @method_decorator(ratelimit(key="user", rate="1/m", block=True))
    @long_call
    @inject
    def post(
        self,
        request,
        vs_service=Provide[Container.core.vs_battle_service],
        usage_port=Provide[Container.infrastructure.usage_port],
    ):
        return _run_vs_battle(request, vs_service, usage_port)


def _run_vs_battle(request, vs_service, usage_port):
    char_a = request.data.get("char_a")
    char_b = request.data.get("char_b")
    char_a_franchise = request.data.get("char_a_franchise")
    char_b_franchise = request.data.get("char_b_franchise")

    if not char_a or not char_b:
        return Response(
            {"error": "Veuillez fournir char_a et char_b."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    # Quota Check (Inférence coûteuse)
    tier = getattr(request, "user_tier", "free")
    if not usage_port.check_quota(request.user.id, tier):
        return Response(
            {"error": "Quota d'IA journalier atteint. Revenez demain !"},
            status=status.HTTP_403_FORBIDDEN,
        )

    # Contrôle AVANT (lecture seule), débit APRÈS le travail — la convention
    # déjà tenue par les labs (`audio.py`, `manga.py`, `spatial.py`), commentée
    # en toutes lettres dans `MangaCleanLabView`.
    #
    # `ensure_berrix` lève 402 sans rien écrire : la propagation en 402 plutôt
    # qu'en 500, que le placement précédent cherchait à obtenir, est conservée —
    # l'appel reste hors du `try`. Ce qui change est l'ORDRE.
    #
    # Ce n'était pas un cas de laboratoire : `run_battle` passe par le brain GPU,
    # qui dort par défaut et rend 404 le temps d'un démarrage à froid. Un joueur
    # perdait 12 Bx pour une erreur 500, sans trace ni recours.
    cout = FEATURE_BX_COSTS["vs_battle"]
    ensure_berrix(request.user, cout)

    try:
        result = vs_service.run_battle(
            char_a_name=char_a,
            char_b_name=char_b,
            char_a_franchise=char_a_franchise,
            char_b_franchise=char_b_franchise,
        )

        # Enregistrement dans la base de données
        battle_record = VsBattle.objects.create(
            char_a_name=char_a,
            char_b_name=char_b,
            char_a_franchise=char_a_franchise,
            char_b_franchise=char_b_franchise,
            char_a_data=result.character_a.model_dump(),
            char_b_data=result.character_b.model_dump(),
            winner=result.winner,
            verdict_summary=result.verdict_summary,
            debate_history=[turn.model_dump() for turn in result.debate_history],
            creator=request.user,
        )

        # Log usage (10 unités par combat Arena)
        usage_port.log_usage(
            engine="arena-vs-battle", units=10, user_id=request.user.id
        )
    except ValueError as ve:
        logger.warning(f"VS Battle validation error: {ve}")
        return Response({"error": str(ve)}, status=status.HTTP_400_BAD_REQUEST)
    except Exception as e:
        logger.error(f"VS Battle internal error: {e}", exc_info=True)
        return Response(
            {"error": "Erreur interne lors de la résolution du combat."},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )

    # Hors du `try`, une fois le combat rendu : un débit qui lèverait ne doit pas
    # être rattrapé en 500 par les branches ci-dessus.
    deduct_berrix(request.user, cout, "Arène — combat IA")

    return Response(
        {
            "id": battle_record.id,
            "character_a": result.character_a.model_dump(),
            "character_b": result.character_b.model_dump(),
            "winner": result.winner,
            "verdict_summary": result.verdict_summary,
            "debate_history": [turn.model_dump() for turn in result.debate_history],
        }
    )


run_vs_battle = VsBattleRunView.as_view()


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def like_vs_battle(request, battle_id):
    """Aime un combat dans l'Arène."""
    try:
        battle = VsBattle.objects.get(id=battle_id)
        if request.user in battle.likes.all():
            battle.likes.remove(request.user)
            liked = False
        else:
            battle.likes.add(request.user)
            liked = True
        return Response(
            {"status": "success", "liked": liked, "likes_count": battle.likes.count()}
        )
    except VsBattle.DoesNotExist:
        return Response(
            {"error": "Combat non trouvé"}, status=status.HTTP_404_NOT_FOUND
        )
