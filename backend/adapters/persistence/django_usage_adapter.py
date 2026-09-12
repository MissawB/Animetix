from datetime import datetime, timedelta
from typing import Optional

from animetix.models import AITokenUsage
from core.domain.services.pricing_service import PricingService
from core.ports.usage_port import UsagePort
from django.db.models import Count, Sum
from django.db.models.functions import TruncDate
from django.utils import timezone


class DjangoUsageAdapter(UsagePort):
    def __init__(self, pricing_service: Optional[PricingService] = None):
        self.pricing_service = pricing_service or PricingService()

    def log_usage(
        self,
        engine: str,
        input_tokens: int = 0,
        output_tokens: int = 0,
        units: int = 0,
        user_id: Optional[int] = None,
        allocated_budget: int = 0,
    ):
        """
        Saves usage to Django database.
        Uses PricingService for accurate cost calculation.
        """
        cost = self.pricing_service.calculate_cost(
            engine=engine,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            units=units,
        )

        AITokenUsage.objects.create(
            user_id=user_id,
            engine=engine,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            total_tokens=input_tokens + output_tokens + units,
            cost_estimate=cost,
            allocated_budget=allocated_budget,
        )

    def get_total_cost(self, since: Optional[datetime] = None) -> float:
        query = AITokenUsage.objects.all()
        if since:
            query = query.filter(created_at__gte=since)
        return query.aggregate(total=Sum("cost_estimate"))["total"] or 0.0

    def check_quota(self, user_id: int, tier: str) -> bool:
        """
        Checks if a user has exceeded their daily quota based on their tier.
        """
        limits = self.pricing_service.get_limits(tier)

        today = timezone.now().date()
        stats = AITokenUsage.objects.filter(
            user_id=user_id, created_at__date=today
        ).aggregate(tokens=Sum("total_tokens"), requests=Count("id"))

        used_tokens = stats["tokens"] or 0
        used_requests = stats["requests"] or 0

        if used_tokens >= limits["daily_tokens"]:
            return False
        if used_requests >= limits["daily_requests"]:
            return False

        return True

    def get_usage_summary(self, user_id: int, tier: str, days: int = 7) -> dict:
        """Le jour en cours contre les limites du palier, et un point par jour.

        Une seule requête groupée par jour ; les jours sans appel sont rendus à
        zéro pour que la courbe de la page ait toujours `days` points, du plus
        ancien à aujourd'hui.
        """
        limits = self.pricing_service.get_limits(tier)
        today = timezone.now().date()
        premier_jour = today - timedelta(days=days - 1)

        par_jour = {
            row["jour"]: row
            for row in (
                AITokenUsage.objects.filter(
                    user_id=user_id, created_at__date__gte=premier_jour
                )
                .annotate(jour=TruncDate("created_at"))
                .values("jour")
                .annotate(
                    tokens=Sum("total_tokens"),
                    requests=Count("id"),
                    cost=Sum("cost_estimate"),
                )
            )
        }

        history = []
        for i in range(days):
            jour = premier_jour + timedelta(days=i)
            row = par_jour.get(jour)
            history.append(
                {
                    "date": jour.isoformat(),
                    "tokens": int(row["tokens"] or 0) if row else 0,
                    "requests": int(row["requests"] or 0) if row else 0,
                }
            )

        aujourd_hui = par_jour.get(today)
        tokens = int(aujourd_hui["tokens"] or 0) if aujourd_hui else 0
        requests = int(aujourd_hui["requests"] or 0) if aujourd_hui else 0
        cost = float(aujourd_hui["cost"] or 0.0) if aujourd_hui else 0.0

        def pourcent(valeur: int, limite: int) -> float:
            if limite <= 0:
                return 100.0
            return min(100.0, round(100.0 * valeur / limite, 2))

        return {
            "tier": tier,
            "limits": {
                "daily_tokens": limits["daily_tokens"],
                "daily_requests": limits["daily_requests"],
            },
            "usage_today": {
                "tokens": tokens,
                "requests": requests,
                "estimated_cost_usd": round(cost, 4),
                "tokens_percent": pourcent(tokens, limits["daily_tokens"]),
                "requests_percent": pourcent(requests, limits["daily_requests"]),
            },
            "history": history,
        }
