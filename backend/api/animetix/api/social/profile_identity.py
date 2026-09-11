"""Identite du profil : lecture, avatar, personnalisation, reglages."""

import uuid  # noqa: E402

from django.contrib.auth.models import User
from django.contrib.auth.validators import UnicodeUsernameValidator
from django.core.exceptions import ValidationError as DjangoValidationError
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,  # noqa: E402
)
from rest_framework import permissions, status
from rest_framework.decorators import action
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response

from ...models import (
    Profile,
)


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


USERNAME_MIN_LEN = 3
USERNAME_MAX_LEN = 30


def _validate_new_username(raw, current_user):
    """Renvoie (pseudo normalise, None) ou (None, (message, statut HTTP)).

    Memes regles que l'inscription (validateur Django : lettres, chiffres et
    ``@.+-_``), longueur bornee, unicite insensible a la casse hors soi-meme."""
    username = (raw or "").strip() if isinstance(raw, str) else ""
    if not USERNAME_MIN_LEN <= len(username) <= USERNAME_MAX_LEN:
        return None, (
            f"Le pseudo doit faire entre {USERNAME_MIN_LEN} et "
            f"{USERNAME_MAX_LEN} caracteres.",
            status.HTTP_400_BAD_REQUEST,
        )
    try:
        UnicodeUsernameValidator()(username)
    except DjangoValidationError:
        return None, (
            "Pseudo invalide : lettres, chiffres et @ . + - _ uniquement.",
            status.HTTP_400_BAD_REQUEST,
        )
    if (
        User.objects.filter(username__iexact=username)
        .exclude(pk=current_user.pk)
        .exists()
    ):
        return None, ("Ce pseudo est deja pris.", status.HTTP_409_CONFLICT)
    return username, None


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


class ProfileIdentityMixin:
    """Actions montees sur `ProfileViewSet` — voir profiles.py."""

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

        new_username = request.data.get("username")
        if new_username is not None:
            username, error = _validate_new_username(new_username, request.user)
            if error:
                message, http_status = error
                return Response({"error": message}, status=http_status)
            if username != request.user.username:
                request.user.username = username
                request.user.save(update_fields=["username"])

        profile.save()
        return Response(
            {
                "status": "updated",
                "username": request.user.username,
                "tier": profile.tier,
                "custom_username_color": profile.custom_username_color,
                "unlocked_badges": profile.unlocked_badges,
            }
        )
