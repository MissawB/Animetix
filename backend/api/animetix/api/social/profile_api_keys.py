"""Cles d'API developpeur."""

import uuid  # noqa: E402

from rest_framework import permissions
from rest_framework.decorators import action
from rest_framework.response import Response


class ProfileApiKeysMixin:
    """Actions montees sur `ProfileViewSet` — voir profiles.py."""

    @action(
        detail=False, methods=["post"], permission_classes=[permissions.IsAuthenticated]
    )
    def generate_api_key(self, request):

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
