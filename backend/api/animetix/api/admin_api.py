from datetime import timedelta

from django.conf import settings
from django.contrib.auth.models import User
from django.core.cache import cache
from django.db import connection
from django.db.models import Sum
from django.utils import timezone
from rest_framework import decorators, permissions, response, status, viewsets
from rest_framework.views import APIView

from ..models import AdEvent, AITokenUsage, DataCurationTicket, Profile
from ..serializers import DataCurationTicketSerializer, UserAdminSerializer
from .throttles import BurstAnonRateThrottle


class UserManagementViewSet(viewsets.ModelViewSet):
    """Gestion des comptes utilisateurs pour les administrateurs."""

    queryset = User.objects.all().order_by("-date_joined")
    serializer_class = UserAdminSerializer
    permission_classes = [permissions.IsAdminUser]

    @decorators.action(detail=True, methods=["post"])
    def toggle_staff(self, request, pk=None):
        user = self.get_object()
        if user == request.user:
            return response.Response(
                {"error": "Vous ne pouvez pas modifier votre propre statut."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        user.is_staff = not user.is_staff
        user.save()
        return response.Response({"status": "updated", "is_staff": user.is_staff})

    @decorators.action(detail=True, methods=["post"])
    def toggle_active(self, request, pk=None):
        user = self.get_object()
        if user == request.user:
            return response.Response(
                {"error": "Vous ne pouvez pas vous désactiver vous-même."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        user.is_active = not user.is_active
        user.save()
        return response.Response({"status": "updated", "is_active": user.is_active})


class DataCurationTicketViewSet(viewsets.ModelViewSet):
    """Dashboard de curation pour les administrateurs."""

    queryset = DataCurationTicket.objects.all().order_by("-created_at")
    serializer_class = DataCurationTicketSerializer
    permission_classes = [permissions.IsAdminUser]

    @decorators.action(detail=True, methods=["post"])
    def resolve(self, request, pk=None):
        ticket = self.get_object()
        ticket.is_resolved = True
        ticket.save()
        return response.Response({"status": "resolved"})

    @decorators.action(detail=False, methods=["get"])
    def stats(self, request):
        total = DataCurationTicket.objects.count()
        pending = DataCurationTicket.objects.filter(is_resolved=False).count()
        resolved = total - pending

        return response.Response(
            {
                "total_tickets": total,
                "pending_tickets": pending,
                "resolved_tickets": resolved,
                "health_score": (
                    round((resolved / total * 100), 1) if total > 0 else 100
                ),
            }
        )


class TTCMonitoringAPIView(APIView):
    permission_classes = [permissions.IsAdminUser]

    def get(self, request):
        today = timezone.now() - timedelta(hours=24)
        qs = AITokenUsage.objects.filter(created_at__gte=today, allocated_budget__gt=0)

        total_allocated = (
            qs.aggregate(Sum("allocated_budget"))["allocated_budget__sum"] or 0
        )
        total_consumed = qs.aggregate(Sum("total_tokens"))["total_tokens__sum"] or 0

        recent_logs = qs.order_by("-created_at")[:50]

        return response.Response(
            {
                "summary": {
                    "total_allocated": total_allocated,
                    "total_consumed": total_consumed,
                    "efficiency": (
                        round((total_consumed / total_allocated * 100), 1)
                        if total_allocated > 0
                        else 100
                    ),
                },
                "logs": [
                    {
                        "id": log.id,
                        "engine": log.engine,
                        "allocated": log.allocated_budget,
                        "consumed": log.total_tokens,
                        "timestamp": log.created_at,
                    }
                    for log in recent_logs
                ],
            }
        )


class AdEventLoggingAPIView(APIView):
    permission_classes = [permissions.AllowAny]
    throttle_classes = [BurstAnonRateThrottle]

    def post(self, request):
        event_type = request.data.get("event_type")
        ad_type = request.data.get("ad_type")

        valid_events = dict(AdEvent.EVENT_TYPES)
        valid_ads = dict(AdEvent.AD_TYPES)

        if event_type not in valid_events or ad_type not in valid_ads:
            return response.Response(
                {"error": "Invalid event_type or ad_type"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        event = AdEvent.objects.create(event_type=event_type, ad_type=ad_type)
        return response.Response(
            {"status": "logged", "id": event.id}, status=status.HTTP_201_CREATED
        )


class AdminFinancialsAPIView(APIView):
    permission_classes = [permissions.IsAdminUser]

    def get(self, request):
        # AI cost aggregation
        total_ai_cost = (
            AITokenUsage.objects.aggregate(Sum("cost_estimate"))["cost_estimate__sum"]
            or 0.0
        )

        cost_by_engine = {}
        engine_costs = AITokenUsage.objects.values("engine").annotate(
            total=Sum("cost_estimate")
        )
        for item in engine_costs:
            cost_by_engine[item["engine"]] = item["total"] or 0.0

        # Ad stats aggregation
        video_impressions = AdEvent.objects.filter(
            ad_type="video", event_type="impression"
        ).count()
        banner_impressions = AdEvent.objects.filter(
            ad_type="banner", event_type="impression"
        ).count()
        clicks = AdEvent.objects.filter(event_type="click").count()

        # Sponsorship stats (donations)
        try:
            gold_sponsors = Profile.objects.filter(
                unlocked_badges__contains="Sponsor Or"
            ).count()
        except Exception:
            # Fallback for database backends that do not support contains lookup (e.g. SQLite in tests)
            gold_sponsors = sum(
                1
                for p in Profile.objects.all()
                if isinstance(p.unlocked_badges, list)
                and "Sponsor Or" in p.unlocked_badges
            )
        total_donations = gold_sponsors * 5.00

        # Base ad revenue calculation
        # Video CPM: $3.00, Banner CPM: $1.00, CPC: $0.15
        estimated_ad_revenue = (
            (video_impressions * 0.003) + (banner_impressions * 0.001) + (clicks * 0.15)
        )

        total_revenue = estimated_ad_revenue + total_donations
        net_margin = total_revenue - total_ai_cost

        # Dynamic advice
        if net_margin >= 0:
            recommendation = "Solde positif. L'écosystème est équilibré financièrement."
        else:
            deficit = abs(net_margin)
            needed_video = int(deficit / 0.003)
            needed_clicks = int(deficit / 0.15)
            recommendation = f"Déficit de ${deficit:.2f}. Il est recommandé de générer {needed_video:,} impressions vidéo supplémentaires ou {needed_clicks:,} clics pour équilibrer."

        return response.Response(
            {
                "total_ai_cost": round(total_ai_cost, 4),
                "cost_by_engine": cost_by_engine,
                "ad_stats": {
                    "video_impressions": video_impressions,
                    "banner_impressions": banner_impressions,
                    "clicks": clicks,
                },
                "donation_stats": {
                    "gold_sponsors": gold_sponsors,
                    "total_donations": round(total_donations, 2),
                },
                "estimated_ad_revenue": round(estimated_ad_revenue, 4),
                "total_revenue": round(total_revenue, 4),
                "net_margin": round(net_margin, 4),
                "recommendation": recommendation,
            }
        )


class AdminEconomicAuditAPIView(APIView):
    """Analyse macro-économique des flux de Berrix (Bx)."""

    permission_classes = [permissions.IsAdminUser]

    def get(self, request):
        from django.db.models import Avg, Max  # noqa: E402

        from ..models import WalletTransaction  # noqa: E402

        # 1. Masse Monétaire
        total_circulation = (
            Profile.objects.aggregate(Sum("wallet_balance"))["wallet_balance__sum"] or 0
        )
        avg_balance = (
            Profile.objects.aggregate(Avg("wallet_balance"))["wallet_balance__avg"] or 0
        )
        max_balance = (
            Profile.objects.aggregate(Max("wallet_balance"))["wallet_balance__max"] or 0
        )

        # 2. Flux (24h)
        today = timezone.now() - timedelta(hours=24)
        minted_24h = (
            WalletTransaction.objects.filter(
                created_at__gte=today, amount__gt=0
            ).aggregate(Sum("amount"))["amount__sum"]
            or 0
        )
        burned_24h = abs(
            WalletTransaction.objects.filter(
                created_at__gte=today, amount__lt=0
            ).aggregate(Sum("amount"))["amount__sum"]
            or 0
        )

        # 3. Répartition par source (Total historique)
        stats_by_type = WalletTransaction.objects.values("transaction_type").annotate(
            total=Sum("amount")
        )
        repartition = {
            item["transaction_type"]: item["total"] for item in stats_by_type
        }

        # 4. Inflation Index (Ratio Mint/Burn sur 7 jours)
        week_ago = timezone.now() - timedelta(days=7)
        minted_7d = (
            WalletTransaction.objects.filter(
                created_at__gte=week_ago, amount__gt=0
            ).aggregate(Sum("amount"))["amount__sum"]
            or 0
        )
        burned_7d = abs(
            WalletTransaction.objects.filter(
                created_at__gte=week_ago, amount__lt=0
            ).aggregate(Sum("amount"))["amount__sum"]
            or 0
        )

        inflation_index = round(minted_7d / burned_7d, 2) if burned_7d > 0 else 0

        return response.Response(
            {
                "currency_name": "Berrix (Bx)",
                "total_circulation": total_circulation,
                "avg_balance": round(avg_balance, 1),
                "max_balance": max_balance,
                "flux_24h": {
                    "minted": minted_24h,
                    "burned": burned_24h,
                    "net": minted_24h - burned_24h,
                },
                "repartition": repartition,
                "inflation_index": inflation_index,
                "status": "Stable" if 0.8 <= inflation_index <= 1.5 else "Volatile",
            }
        )


class AdminHealthAPIView(APIView):
    """Etat des dependances d'infrastructure, pour la page « System Core ».

    Cree le 2026-09-10. `HealthPage` interrogeait cette URL toutes les 30 s
    depuis toujours : elle n'existait pas, et les tuiles affichaient
    `undefined`.

    Trois choix, chacun impose par un fait mesure :

    - LE BRAIN N'EST PAS SONDE. A 30 s d'intervalle, une sonde le reveillerait
      deux fois par minute -- le mecanisme mesure a ~35 demarrages L4 par jour
      pour zero utilisateur, celui qui a fait couper l'ingestion nocturne. On
      dit qu'on ne sait pas, et on renvoie au panneau qui mesure vraiment.
    - IL N'Y A PLUS DE CELERY. `settings.py` le declare decommissionne au profit
      des Cloud Run Jobs, et `enqueue_task` passe par Cloud Tasks en production,
      en execution immediate en developpement. Annoncer une tuile « Celery »
      decrirait un composant PARTI.
    - POSTGRES etait cable en dur sur « Connected » dans la page. La page rendant
      cote client, elle l'affichait meme API injoignable. Le statut vient d'ici,
      apres une vraie requete.

    Les libelles sont ceux que `HealthCard` sait lire : « Online » et
    « Connected » passent en vert, le reste en neutre ou en rouge.
    """

    permission_classes = [permissions.IsAdminUser]

    _CLE_SONDE = "admin_health:probe"

    def _base(self) -> str:
        try:
            with connection.cursor() as curseur:
                curseur.execute("SELECT 1")
                curseur.fetchone()
            return "Connected"
        except Exception:
            return "Offline"

    def _cache(self) -> str:
        """Un ALLER-RETOUR, pas un `set` qui n'a pas leve.

        Une instance saturee accepte l'ecriture et rend `None` a la lecture :
        elle est inutilisable, et un simple « ca n'a pas leve » l'aurait
        declaree en ligne.
        """
        try:
            cache.set(self._CLE_SONDE, "1", timeout=30)
            return "Online" if cache.get(self._CLE_SONDE) == "1" else "Offline"
        except Exception:
            return "Offline"

    def _taches(self) -> str:
        """Le mecanisme REEL, nomme comme tel.

        En developpement `enqueue_task` execute immediatement ; en production il
        pousse vers Cloud Tasks, et ce qu'on peut affirmer sans appel sortant
        est que la file est CONFIGUREE -- pas qu'elle repond. Le libelle le dit.
        """
        if not getattr(settings, "IS_PRODUCTION", False):
            return "Eager (dev)"
        file = getattr(settings, "GCP_TASKS_QUEUE_NAME", None) or ""
        return "Cloud Tasks configuré" if file else "Non configuré"

    def get(self, request):
        return response.Response(
            {
                "db_status": self._base(),
                "cache_status": self._cache(),
                "tasks_status": self._taches(),
                # Volontairement non sonde : voir le docstring de la classe.
                "brain_status": "Non sondé",
                "brain_note": (
                    "Non sondé ici : une requête toutes les 30 s réveillerait le "
                    "GPU en continu. Voir le panneau Cluster Health."
                ),
            }
        )
