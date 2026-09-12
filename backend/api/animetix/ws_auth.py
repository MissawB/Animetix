"""Authentification WebSocket par jeton Firebase.

L'app s'authentifie par jeton Bearer (Firebase) sur chaque requête HTTP et
n'ouvre JAMAIS de session Django. `AuthMiddlewareStack` — qui ne connaît que
la session — rend donc `scope["user"]` anonyme pour tout le monde, et les
consumers qui en dépendent (Duel ferme, Notifications ferme, Club, Sketchix
ne lie pas le joueur à son compte) tournent à vide en production.

Ce middleware complète la pile : si la session n'a donné personne et que le
handshake porte le sous-protocole `["bearer", <id_token>]`, le jeton est
vérifié par le MÊME authentificateur DRF que les requêtes HTTP et
l'utilisateur est posé dans le scope. Le jeton voyage dans
`Sec-WebSocket-Protocol`, jamais dans l'URL : une query string finit dans les
journaux d'accès (proxy, Cloud Run). Un navigateur qui propose des
sous-protocoles ferme la connexion si le serveur n'en confirme aucun :
`BaseConsumer.accept` répond « bearer » (voir `consumers/base.py`).
"""

from typing import Any, Dict, Optional

from channels.db import database_sync_to_async
from rest_framework.exceptions import AuthenticationFailed

from .auth import GoogleIdentityAuthentication

BEARER_SUBPROTOCOL = "bearer"


def bearer_subprotocol_token(scope: Dict[str, Any]) -> Optional[str]:
    """Le jeton porté par `["bearer", <token>]`, ou None."""
    subprotocols = scope.get("subprotocols") or []
    if len(subprotocols) >= 2 and subprotocols[0] == BEARER_SUBPROTOCOL:
        token = subprotocols[1]
        return token if isinstance(token, str) and token else None
    return None


def authenticate_firebase_token(token: str):
    """L'utilisateur derrière un jeton Firebase, ou None. Synchrone (accès
    base) : à appeler via `database_sync_to_async` depuis l'ASGI."""

    class _Req:
        META = {"HTTP_AUTHORIZATION": f"Bearer {token}"}

    try:
        result = GoogleIdentityAuthentication().authenticate(_Req())
    except AuthenticationFailed:
        return None
    return result[0] if result else None


class FirebaseTokenAuthMiddleware:
    """À placer SOUS `AuthMiddlewareStack` : ne touche qu'un scope WebSocket
    dont l'utilisateur de session est absent ou anonyme."""

    def __init__(self, inner):
        self.inner = inner

    async def __call__(self, scope, receive, send):
        if scope.get("type") == "websocket":
            user = scope.get("user")
            if user is None or getattr(user, "is_anonymous", True):
                token = bearer_subprotocol_token(scope)
                if token:
                    resolved = await database_sync_to_async(
                        authenticate_firebase_token
                    )(token)
                    if resolved is not None:
                        scope = dict(scope, user=resolved)
        return await self.inner(scope, receive, send)
