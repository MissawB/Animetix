"""Shared helpers for native async Server-Sent-Events (SSE) views."""

import json

from asgiref.sync import sync_to_async
from django.http import StreamingHttpResponse
from django_ratelimit.core import is_ratelimited
from django_ratelimit.exceptions import Ratelimited

from animetix.ws_auth import authenticate_firebase_token


async def astream_user(request):
    """L'utilisateur d'une vue SSE, résolu comme DRF le ferait.

    Ces vues sont des `django.views.View` async : `request.auser()` ne lit que
    la session Django, qui n'existe jamais ici (auth Firebase seule, la route de
    login Django n'a aucun appelant front). Mesuré en prod le 2026-09-19 : tout
    visiteur connecté prenait 402 « Vous devez être connecté » sur les cinq
    flux facturés. Même famille que les WebSockets (`ws_auth.py`).

    Ordre : session authentifiée, sinon `Authorization: Bearer <jeton Firebase>`
    vérifié par `GoogleIdentityAuthentication` (accès base, donc hors boucle),
    sinon l'anonyme de la session — que la garde de facturation refuse en 402.
    """
    user = await request.auser()
    if getattr(user, "is_authenticated", False):
        return user
    parts = request.META.get("HTTP_AUTHORIZATION", "").split()
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return user
    resolved = await sync_to_async(authenticate_firebase_token)(parts[1])
    return resolved or user


async def check_rate_limit(request, group, rate="5/m"):
    """Rate-limit guard for async views (equivalent of the sync @ratelimit
    decorator). Raises Ratelimited (a PermissionDenied subclass -> 403)."""
    limited = await sync_to_async(is_ratelimited)(
        request=request,
        group=group,
        key="user_or_ip",
        rate=rate,
        method="GET",
        increment=True,
    )
    if limited:
        raise Ratelimited()


def sse_stream_response(event_aiter):
    """Wrap an async iterator of JSON-serializable dict events into an SSE
    StreamingHttpResponse, with a {'type':'error'} fallback frame on exception."""

    async def _gen():
        try:
            async for event in event_aiter:
                yield f"data: {json.dumps(event)}\n\n"
        except Exception as e:
            yield f"data: {json.dumps({'type': 'error', 'content': str(e)})}\n\n"

    response = StreamingHttpResponse(_gen(), content_type="text/event-stream")
    response["Cache-Control"] = "no-cache"
    return response
