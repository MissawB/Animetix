"""Profil utilisateur : reglages, personnalisation, portefeuille."""

import uuid  # noqa: E402

from pydantic import BaseModel, ConfigDict, Field, ValidationError  # noqa: E402
from rest_framework import permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response

from ...models import (
    Profile,
)
from ...serializers import (
    ProfileSerializer,
)


def _sniff_image_ext(head: bytes):
    """Renvoie l'extension d'un format raster sûr d'après les octets d'en-tête,
    ou None. Ne se fie jamais au content_type/nom fournis par le client ; rejette
    de fait SVG/HTML/XML (vecteurs de XSS stocké)."""
    if head.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if head.startswith((b"GIF87a", b"GIF89a")):
        return "gif"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "webp"
    return None


class PersonalizationFeaturesSchema(BaseModel):
    """Bascules de features de l'hyper-personnalisation."""

    aura: bool = True
    font: bool = True
    accent: bool = True

    model_config = ConfigDict(extra="forbid")


class PersonalizationSchema(BaseModel):
    """Schéma strict des réglages d'hyper-personnalisation (anti-XSS / JSON
    volumineux). Doit refléter le shape envoyé par le store frontend."""

    mode: str = Field(default="auto", pattern="^(auto|manual)$")
    manual_archetype: str | None = Field(default=None, max_length=40)
    intensity_multiplier: float = Field(default=1.0, ge=0, le=2)
    features: PersonalizationFeaturesSchema = Field(
        default_factory=PersonalizationFeaturesSchema
    )

    model_config = ConfigDict(extra="forbid")


class ProfileViewSet(viewsets.ModelViewSet):
    """API endpoint pour visualiser et modifier les profils utilisateurs."""

    queryset = Profile.objects.all().select_related("user")
    serializer_class = ProfileSerializer
    permission_classes = [permissions.IsAuthenticatedOrReadOnly]
    lookup_field = "user__username"

    @action(
        detail=False, methods=["get"], permission_classes=[permissions.IsAuthenticated]
    )
    def me(self, request):
        serializer = self.get_serializer(request.user.profile)
        return Response(serializer.data)

    @action(
        detail=False,
        methods=["post"],
        permission_classes=[permissions.IsAuthenticated],
        parser_classes=[MultiPartParser, FormParser],
    )
    def avatar(self, request):
        """Téléverse la photo de profil de l'utilisateur connecté."""
        file = request.FILES.get("avatar")
        if not file:
            return Response(
                {"error": "Aucun fichier fourni."}, status=status.HTTP_400_BAD_REQUEST
            )
        if file.size > 5 * 1024 * 1024:
            return Response(
                {"error": "Image trop lourde (max 5 Mo)."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        # Le content_type client est falsifiable : on valide les octets réels
        # (magic bytes). Seuls des formats raster sûrs passent — cela rejette
        # explicitement SVG/HTML/XML, vecteurs de XSS stocké s'ils étaient servis
        # inline en same-origin.
        ext = _sniff_image_ext(file.read(16))
        file.seek(0)
        if ext is None:
            return Response(
                {"error": "Format non supporté (JPEG, PNG, WEBP ou GIF)."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        # Nom de fichier généré côté serveur — jamais celui fourni par le client.
        file.name = f"{uuid.uuid4().hex}.{ext}"
        profile = request.user.profile
        profile.avatar = file
        profile.save()
        serializer = self.get_serializer(profile)
        return Response(serializer.data)

    @action(
        detail=False, methods=["post"], permission_classes=[permissions.IsAuthenticated]
    )
    def update_personalization(self, request):
        try:
            # Validation stricte du JSON entrant via Pydantic
            validated_data = PersonalizationSchema(**request.data).model_dump()

            profile = request.user.profile
            profile.personalization_settings = validated_data
            profile.save()
            return Response(
                {"status": "updated", "settings": profile.personalization_settings}
            )
        except ValidationError as e:
            # En cas de payload non conforme (clés interdites, valeurs erronées), on bloque
            return Response(
                {"error": "Invalid personalization settings.", "details": e.errors()},
                status=status.HTTP_400_BAD_REQUEST,
            )

    @action(
        detail=False,
        methods=["patch"],
        permission_classes=[permissions.IsAuthenticated],
    )
    def update_settings(self, request):
        profile = request.user.profile

        # Autoriser uniquement la mise à jour du tier (en environnement de démo) et des infos liées
        tier = request.data.get("tier")
        if tier in dict(Profile.TIERS).keys():
            profile.tier = tier

        custom_color = request.data.get("custom_username_color")
        if custom_color is not None:
            badges = (
                list(profile.unlocked_badges)
                if isinstance(profile.unlocked_badges, list)
                else []
            )
            if "Sponsor Or" in badges:
                import re  # noqa: E402

                if custom_color == "" or re.match(
                    r"^#(?:[0-9a-fA-F]{3}){1,2}$", custom_color
                ):
                    profile.custom_username_color = custom_color or None
                else:
                    return Response(
                        {"error": "Invalid color format. Use hex color e.g. #FFD700"},
                        status=status.HTTP_400_BAD_REQUEST,
                    )
            else:
                return Response(
                    {
                        "error": "Vous devez soutenir le serveur pour personnaliser votre couleur de pseudo."
                    },
                    status=status.HTTP_403_FORBIDDEN,
                )

        profile.save()
        return Response(
            {
                "status": "updated",
                "tier": profile.tier,
                "custom_username_color": profile.custom_username_color,
                "unlocked_badges": profile.unlocked_badges,
            }
        )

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

    @action(
        detail=False, methods=["post"], permission_classes=[permissions.IsAuthenticated]
    )
    def generate_api_key(self, request):
        import uuid  # noqa: E402

        profile = request.user.profile
        new_key = f"atx_{uuid.uuid4().hex}"
        profile.set_api_key(new_key)
        profile.save()
        return Response(
            {
                "api_key": new_key,
                "message": "Store this key safely. It will not be shown again.",
            }
        )

    @action(
        detail=False, methods=["post"], permission_classes=[permissions.IsAuthenticated]
    )
    def revoke_api_key(self, request):
        profile = request.user.profile
        profile.api_key_hash = None
        profile.save()
        return Response({"status": "revoked"})
