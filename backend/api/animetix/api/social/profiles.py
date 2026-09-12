"""Profil utilisateur : reglages, personnalisation, portefeuille."""

from rest_framework import permissions, viewsets

from ...models import (
    Profile,
)
from ...serializers import (
    ProfileSerializer,
)
from .profile_api_keys import ProfileApiKeysMixin
from .profile_identity import ProfileIdentityMixin
from .profile_usage import ProfileUsageMixin
from .profile_wallet import ProfileWalletMixin


class ProfileViewSet(
    ProfileIdentityMixin,
    ProfileWalletMixin,
    ProfileApiKeysMixin,
    ProfileUsageMixin,
    viewsets.GenericViewSet,
):
    """Actions sur SON profil (`me/`, `avatar/`, `update_settings/`, portefeuille,
    cles API). Volontairement sans liste ni detail : en ModelViewSet sous
    IsAuthenticatedOrReadOnly, `/profiles/` livrait tous les profils (e-mail,
    solde, cle API) a un anonyme et `/profiles/<username>/` acceptait un PATCH
    de n'importe quel membre sur n'importe quel profil. Le profil public d'un
    autre membre, c'est `/profile/<username>/` (ProfileDetailView)."""

    queryset = Profile.objects.all().select_related("user")
    serializer_class = ProfileSerializer
    permission_classes = [permissions.IsAuthenticated]
