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
from .profile_wallet import ProfileWalletMixin


class ProfileViewSet(
    ProfileIdentityMixin,
    ProfileWalletMixin,
    ProfileApiKeysMixin,
    viewsets.ModelViewSet,
):
    """API endpoint pour visualiser et modifier les profils utilisateurs."""

    queryset = Profile.objects.all().select_related("user")
    serializer_class = ProfileSerializer
    permission_classes = [permissions.IsAuthenticatedOrReadOnly]
    lookup_field = "user__username"
