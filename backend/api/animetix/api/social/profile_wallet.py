"""Portefeuille : dons et recharge quotidienne."""

from rest_framework import permissions, status
from rest_framework.decorators import action
from rest_framework.response import Response


class ProfileWalletMixin:
    """Actions montees sur `ProfileViewSet` — voir profiles.py."""

    @action(
        detail=False, methods=["post"], permission_classes=[permissions.IsAuthenticated]
    )
    def claim_donation(self, request):
        profile = request.user.profile
        badges = (
            list(profile.unlocked_badges)
            if isinstance(profile.unlocked_badges, list)
            else []
        )
        if "Sponsor Or" not in badges:
            badges.append("Sponsor Or")
            profile.unlocked_badges = badges

        if not profile.custom_username_color:
            profile.custom_username_color = "#FFD700"

        profile.save()
        serializer = self.get_serializer(profile)
        return Response(serializer.data)

    @action(
        detail=False, methods=["post"], permission_classes=[permissions.IsAuthenticated]
    )
    def refill_quota(self, request):
        """
        Réinitialise l'utilisation quotidienne de quota de l'utilisateur
        et crédite un bonus de secours, au plus une fois par période.

        Le cooldown est porté par la base (date du dernier `daily_grant`) et non
        par un throttle : un throttle vit dans le cache, donc un vidage de cache
        rouvrirait le robinet. Ici, seule une transaction efface le droit.
        """
        from datetime import timedelta  # noqa: E402

        from core.domain.services.berrix_economy import (  # noqa: E402
            DAILY_GRANT_BX,
            DAILY_GRANT_COOLDOWN_HOURS,
        )
        from django.utils import timezone  # noqa: E402

        from ...models import AITokenUsage, WalletTransaction  # noqa: E402

        cooldown = timedelta(hours=DAILY_GRANT_COOLDOWN_HOURS)
        dernier = (
            WalletTransaction.objects.filter(
                user=request.user, transaction_type="daily_grant"
            )
            .order_by("-created_at")
            .first()
        )
        if dernier is not None and timezone.now() - dernier.created_at < cooldown:
            prochain = dernier.created_at + cooldown
            return Response(
                {
                    "status": "cooldown",
                    "prochain_credit": prochain.isoformat(),
                    "message": (
                        "Recharge déjà utilisée. Prochain crédit possible "
                        f"le {prochain:%d/%m/%Y à %H:%M} UTC."
                    ),
                },
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )

        today = timezone.now().date()
        deleted_count, _ = AITokenUsage.objects.filter(
            user=request.user, created_at__date=today
        ).delete()

        amount = DAILY_GRANT_BX
        profile = request.user.profile
        profile.wallet_balance += amount
        profile.save()

        WalletTransaction.objects.create(
            user=request.user,
            amount=amount,
            transaction_type="daily_grant",
            description="Recharge de secours (Reset Quota)",
        )

        return Response(
            {
                "status": "refilled",
                "deleted_records": deleted_count,
                "new_balance": profile.wallet_balance,
                "message": f"Votre quota a été réinitialisé et {amount} Bx ont été injectés.",
            }
        )
