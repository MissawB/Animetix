"""Shared helpers for native async Server-Sent-Events (SSE) views."""

import asyncio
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


KEEPALIVE_S = 20.0


def sse_stream_response(event_aiter, keepalive_s: float = KEEPALIVE_S):
    """Wrap an async iterator of JSON-serializable dict events into an SSE
    StreamingHttpResponse, with a {'type':'error'} fallback frame on exception.

    Un commentaire SSE (`: keepalive`) part dès l'ouverture puis à chaque
    silence de `keepalive_s`. Mesuré en prod le 2026-09-19/20 : derrière
    Cloudflare, 100 s sans un octet — avant le premier événement (garde-fou,
    routeur et complexité sur un brain qui recharge son 27B) ou entre deux —
    et le flux meurt en 524, page vide côté visiteur. L'attente de l'événement
    suivant n'est jamais annulée (annuler = tuer l'appel LLM en cours) : on
    attend la même tâche par tranches.
    """

    # Le producteur vit dans UNE tâche : une tâche par `__anext__` copierait le
    # contexte à chaque pas, et un `ContextVar` posé dans le flux (le budget de
    # `request_budget`) ne pourrait plus être rendu (« token created in a
    # different Context »).
    _END = object()

    async def _produce(queue: asyncio.Queue):
        try:
            async for event in event_aiter:
                await queue.put(event)
        except Exception as e:  # rendu en cadre d'erreur par le consommateur
            await queue.put(e)
        finally:
            await queue.put(_END)

    async def _gen():
        yield ": keepalive\n\n"
        queue: asyncio.Queue = asyncio.Queue()
        producer = asyncio.ensure_future(_produce(queue))
        pending = None
        try:
            while True:
                if pending is None:
                    pending = asyncio.ensure_future(queue.get())
                done, _ = await asyncio.wait({pending}, timeout=keepalive_s)
                if not done:
                    yield ": keepalive\n\n"
                    continue
                item = pending.result()
                pending = None
                if item is _END:
                    return
                if isinstance(item, Exception):
                    yield f"data: {json.dumps({'type': 'error', 'content': str(item)})}\n\n"
                    return
                yield f"data: {json.dumps(item)}\n\n"
        finally:
            if pending is not None and not pending.done():
                pending.cancel()
            if not producer.done():
                producer.cancel()

    response = StreamingHttpResponse(_gen(), content_type="text/event-stream")
    response["Cache-Control"] = "no-cache"
    return response
