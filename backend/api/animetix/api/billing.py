from animetix_project.logging_config import get_logger
from core.domain.services.berrix_economy import (
    DAILY_GRANT_BX,
    DAILY_GRANT_COOLDOWN_HOURS,
    FEATURE_BX_COSTS,
    MINING_REWARD_BX,
    ad_reward_bx,
)
from core.domain.services.rewarded_ad_verifier import verify_rewarded_ad
from django.conf import settings
from django.core.cache import cache
from django.db import InterfaceError, OperationalError, connection, transaction
from rest_framework import permissions, status
from rest_framework.exceptions import APIException
from rest_framework.response import Response
from rest_framework.views import APIView

from ..models import Profile, WalletTransaction
from .throttles import BxCreditThrottle

logger = get_logger(__name__)

# Délai entre deux crédits de présence (`WalletMineView`). Publié par
# `WalletCostsView` pour que la page Berrix affiche le vrai nombre.
MINE_COOLDOWN_SECONDS = 180


class PaymentRequired(APIException):
    status_code = 402
    default_detail = (
        "Fonds insuffisants. Veuillez recharger vos Berrix (Bx) dans la Power Station."
    )
    default_code = "payment_required"


def ensure_berrix(user, amount: int) -> None:
    """Vérifie que l'utilisateur peut payer, SANS rien écrire.

    Sert à refuser tout de suite une demande impayable, avant d'engager un
    travail coûteux (ex : un appel au brain GPU) — le débit lui-même
    n'a lieu qu'une fois le résultat produit, via `deduct_berrix`, pour
    qu'une panne d'infrastructure ne soit jamais facturée.
    """
    if not user.is_authenticated:
        raise PaymentRequired(
            "Vous devez être connecté pour utiliser cette fonctionnalité."
        )
    logger.info("Contrôle du solde : %s Bx demandés", amount)
    solde = Profile.objects.get(user=user).wallet_balance
    logger.info("Contrôle du solde : %s Bx disponibles", solde)
    if solde < amount:
        raise PaymentRequired()


def deduct_berrix(user, amount: int, description: str):
    """
    Déduit des Berrix (Bx) du portefeuille de l'utilisateur de manière atomique.
    Lève une exception PaymentRequired (HTTP 402) si le solde est insuffisant.
    """

    if not user.is_authenticated:
        # Les invités pourraient avoir un budget temporaire basé sur l'IP, mais pour l'instant on force l'auth.
        raise PaymentRequired(
            "Vous devez être connecté pour utiliser cette fonctionnalité."
        )

    # Le débit vient APRÈS le travail, et le travail d'un lab lourd dure des
    # minutes : la connexion base du fil, ouverte au contrôle du solde puis
    # inactive, a été fermée par Neon entre-temps (« SSL connection has been
    # closed unexpectedly », prod 2026-09-19 : une traduction manga réussie en
    # 13 min, 500 au débit, rien reçu, rien facturé, GPU perdu). Une connexion
    # morte se rouvre d'elle-même au prochain accès si on la ferme d'abord.
    connection.close_if_unusable_or_obsolete()
    try:
        _debiter(user, amount, description)
    except (OperationalError, InterfaceError) as exc:
        logger.warning("Débit : connexion base morte, on la rouvre (%s)", exc)
        connection.close()
        _debiter(user, amount, description)


def _debiter(user, amount: int, description: str) -> None:
    with transaction.atomic():
        # Select for update to prevent race conditions
        profile = Profile.objects.select_for_update().get(user=user)

        if profile.wallet_balance < amount:
            raise PaymentRequired()

        profile.wallet_balance -= amount
        profile.save()

        WalletTransaction.objects.create(
            user=user,
            amount=-amount,
            transaction_type="ai_usage",
            description=description,
        )


class WalletMineView(APIView):
    """
    Endpoint pour le minage passif de Berrix (Bx).
    Crédite le portefeuille de l'utilisateur s'il a passé assez de temps sur le site.
    """

    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        user = request.user
        cache_key = f"last_mine_{user.id}"

        # Anti-spam : délai minimal entre deux crédits (MINE_COOLDOWN_SECONDS)
        last_mine = cache.get(cache_key)
        if last_mine:
            return Response(
                {
                    "error": "Cooldown active",
                    "message": "Le minage neuronal prend du temps. Attendez encore un peu.",
                },
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )

        # Loss-leader marketing borné (aucun revenu réel) — source: berrix_economy
        amount = MINING_REWARD_BX

        try:
            with transaction.atomic():
                profile = user.profile
                profile.wallet_balance += amount
                profile.save()

                WalletTransaction.objects.create(
                    user=user,
                    amount=amount,
                    transaction_type="ad_passive",
                    description="Minage passif (Berrix)",
                )

            # Poser le verrou de cooldown
            cache.set(
                cache_key, True, timeout=175
            )  # 175s pour être un peu plus souple que le setInterval frontend

            return Response(
                {
                    "status": "success",
                    "new_balance": profile.wallet_balance,
                    "earned": amount,
                }
            )
        except Exception as e:
            logger.error(f"WalletMine Error: {e}")
            return Response({"error": "Failed to credit Berrix"}, status=500)


class WalletWatchAdView(APIView):
    """
    Endpoint pour la recharge active via Reward Ads (Berrix).
    """

    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [BxCreditThrottle]

    def post(self, request):
        user = request.user

        # SSV : la récompense doit venir d'un réseau rewarded dédié (jamais
        # AdSense) et être vérifiée avant crédit. Dès qu'un vrai réseau est
        # configuré, un jeton signé valide est requis.
        #
        # En mode stub (aucun réseau configuré), le crédit n'est autorisé QUE
        # en développement. `REWARDED_ADS_PROVIDER` ne peut pas servir
        # d'interrupteur : on a de bonnes raisons de ne pas le poser en
        # production tant qu'AdSense n'est pas validé, donc le stub y est
        # l'état normal — et il créditait sans aucune preuve de visionnage.
        reward_token = request.data.get("reward_token")
        if not verify_rewarded_ad(reward_token, stub_autorise=settings.DEBUG):
            return Response(
                {"error": "Rewarded ad verification failed"},
                status=status.HTTP_402_PAYMENT_REQUIRED,
            )

        # Récompense calibrée pour garder la marge sur les Bx financés par pub
        amount = ad_reward_bx()

        try:
            with transaction.atomic():
                profile = user.profile
                profile.wallet_balance += amount
                profile.save()

                WalletTransaction.objects.create(
                    user=user,
                    amount=amount,
                    transaction_type="ad_active",
                    description="Recharge active (Berrix)",
                )

            return Response(
                {
                    "status": "success",
                    "new_balance": profile.wallet_balance,
                    "earned": amount,
                }
            )
        except Exception as e:
            logger.error(f"WalletWatchAd Error: {e}")
            return Response({"error": "Failed to credit Berrix"}, status=500)


class WalletBalanceView(APIView):
    """
    Récupère le solde actuel et l'historique récent des transactions.
    """

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        user = request.user

        page_num = request.query_params.get("page", "1")
        page_size_num = request.query_params.get("page_size", "10")
        tx_type = request.query_params.get("type", "all")
        direction = request.query_params.get("direction", "all")

        try:
            page = int(page_num)
            if page < 1:
                page = 1
        except ValueError:
            page = 1

        try:
            page_size = int(page_size_num)
            if page_size < 1:
                page_size = 10
        except ValueError:
            page_size = 10

        queryset = WalletTransaction.objects.filter(user=user)

        if tx_type != "all" and tx_type:
            queryset = queryset.filter(transaction_type=tx_type)

        if direction == "credit":
            queryset = queryset.filter(amount__gt=0)
        elif direction == "debit":
            queryset = queryset.filter(amount__lt=0)

        queryset = queryset.order_by("-created_at")

        from django.core.paginator import Paginator

        paginator = Paginator(queryset, page_size)

        try:
            tx_page = paginator.page(page)
        except Exception:
            tx_page = (
                paginator.page(paginator.num_pages) if paginator.num_pages > 0 else []
            )

        history = [
            {
                "amount": t.amount,
                "type": t.transaction_type,
                "description": t.description,
                "date": t.created_at,
            }
            for t in tx_page
        ]

        return Response(
            {
                "balance": user.profile.wallet_balance,
                "history": history,
                "pagination": {
                    "page": page,
                    "page_size": page_size,
                    "total_count": paginator.count,
                    "total_pages": paginator.num_pages,
                    "has_next": (
                        tx_page.has_next() if hasattr(tx_page, "has_next") else False
                    ),
                    "has_prev": (
                        tx_page.has_previous()
                        if hasattr(tx_page, "has_previous")
                        else False
                    ),
                },
            }
        )


class WalletCostsView(APIView):
    """Les nombres que la page Berrix affiche : la table des prix par fonction
    et les constantes de gain (crédit du jour, présence).

    Public : ces prix ne sont pas un secret, et la page les lit ici plutôt
    que de les recopier — une variable d'environnement qui change un tarif
    change la page sans redéploiement du front. La liste n'est pas filtrée
    côté serveur : le front choisit ce qu'il montre (une clé présente dans la
    table mais non prélevée, comme `akinetix_rl`, n'a pas à être affichée).
    """

    permission_classes = [permissions.AllowAny]

    def get(self, request):
        return Response(
            {
                "feature_costs": dict(FEATURE_BX_COSTS),
                "daily_grant_bx": DAILY_GRANT_BX,
                "daily_grant_cooldown_hours": DAILY_GRANT_COOLDOWN_HOURS,
                "mining_reward_bx": MINING_REWARD_BX,
                "mining_cooldown_seconds": MINE_COOLDOWN_SECONDS,
            }
        )
