"""L'appel long en flux : une vue lourde servie en SSE pour passer sous la
coupure du domaine.

Mesuré en prod le 2026-09-18 : le Worker Cloudflare coupe toute requête à
125 s (neuf sur neuf), le service Cloud Run à 300 s, et un premier chargement
de modèle sur le L4 prend des minutes. Un travail coupé côté client continue
côté serveur — jusqu'à facturer.

Ici, la vue garde son code (contrôle du solde avant, travail, débit après).
`@long_call` sur son `post` :

- sans `Accept: text/event-stream`, rien ne change : JSON, sous le budget
  `LAB_REQUEST_BUDGET_S` (110 s, la coupure du domaine) — chemin de la sonde ;
- avec, la vue tourne dans un fil sous `LONG_CALL_BUDGET_S` (840 s, sous les
  900 s du service), et la réponse est un flux qui émet `: open` tout de
  suite, `: keepalive` toutes les 10 s, puis UN événement `result` portant le
  statut HTTP et le corps JSON de la vue.

Le générateur est asynchrone, et ce n'est pas un détail : sous ASGI, Django
consomme un itérateur synchrone d'un bloc (`list()`), ce qui annulerait le
flux. Sous le client de test synchrone, Django rabat l'itérateur asynchrone en
liste — ce qui suffit aux tests.

Spec : docs/specs/2026-09-18-labs-long-call-design.md.
"""

from __future__ import annotations

import asyncio
import functools
import json
import logging
import os
import threading
import time
from concurrent.futures import Future, ThreadPoolExecutor
from typing import Any, AsyncIterator, Callable, Optional

from core.utils.request_budget import request_budget
from django.db import connections
from django.http import StreamingHttpResponse
from rest_framework.exceptions import APIException
from rest_framework.response import Response

logger = logging.getLogger("animetix.api.long_call")

KEEPALIVE_EVERY_S = 10.0
POLL_EVERY_S = 1.0

_executor: Optional[ThreadPoolExecutor] = None


def long_call_budget_s() -> float:
    """840 s par défaut : sous les 900 s du service web, réglable sans redéployer."""
    return float(os.getenv("LONG_CALL_BUDGET_S", "840"))


def _pool() -> ThreadPoolExecutor:
    global _executor
    if _executor is None:
        _executor = ThreadPoolExecutor(
            max_workers=int(os.getenv("LONG_CALL_WORKERS", "8")),
            thread_name_prefix="long-call",
        )
    return _executor


def wants_stream(request: Any) -> bool:
    """`Accept: text/event-stream, application/json;q=0.9` — le client annonce
    aussi JSON, sinon la négociation DRF rend 406 (aucun renderer SSE)."""
    accept = request.META.get("HTTP_ACCEPT", "") if hasattr(request, "META") else ""
    return "text/event-stream" in accept


def _outcome(
    view: Any, post: Callable[..., Any], request: Any, args: tuple, kwargs: dict
) -> dict:
    """Exécute la vue dans le fil et rend `{"status", "body"}`, quoi qu'il arrive."""
    started = time.monotonic()
    logger.info(
        "Appel long : fil démarré (%s) pour %s",
        threading.current_thread().name,
        request.path,
    )
    try:
        with request_budget(long_call_budget_s()):
            response = post(view, request, *args, **kwargs)
        logger.info(
            "Appel long : vue terminée en %.1fs (HTTP %s)",
            time.monotonic() - started,
            getattr(response, "status_code", "?"),
        )
    except APIException as exc:
        # Le même chemin que `dispatch` : `ensure_berrix` lève un 402 typé,
        # `handle_exception` le rend en Response comme hors du flux.
        response = view.handle_exception(exc)
    except Exception:  # noqa: BLE001 - la vue a déjà ses branches ; ceci est le filet
        logger.exception("Appel long : la vue a levé")
        return {"status": 500, "body": {"error": "Internal server error"}}
    finally:
        # SessionMiddleware a déjà enregistré la session au renvoi du flux,
        # AVANT ce fil : ce que la vue y a écrit serait perdu (l'historique du
        # compagnon repartait vide à chaque tour). Le fil l'enregistre lui-même.
        session = getattr(request, "session", None)
        if session is not None and getattr(session, "modified", False):
            try:
                session.save()
            except Exception:  # noqa: BLE001 - la réponse de la vue prime
                logger.exception("Appel long : session non enregistrée")
        # Un fil qui n'est pas celui de la requête : Django n'y ferme rien.
        connections.close_all()
    body = response.data if isinstance(response, Response) else None
    return {"status": int(response.status_code), "body": body}


async def _events(future: "Future[dict]") -> AsyncIterator[bytes]:
    logger.info("Appel long : flux ouvert")
    yield b": open\n\n"
    last_beat = time.monotonic()
    while not future.done():
        await asyncio.sleep(POLL_EVERY_S)
        if time.monotonic() - last_beat >= KEEPALIVE_EVERY_S:
            last_beat = time.monotonic()
            yield b": keepalive\n\n"
    payload = json.dumps(future.result(), ensure_ascii=False, default=str)
    yield f"event: result\ndata: {payload}\n\n".encode("utf-8")


def long_call(post: Callable[..., Any]) -> Callable[..., Any]:
    """Décorateur du `post` d'une vue DRF lourde (voir le module)."""

    @functools.wraps(post)
    def wrapper(self: Any, request: Any, *args: Any, **kwargs: Any) -> Any:
        if not wants_stream(request):
            with request_budget():
                return post(self, request, *args, **kwargs)

        # Le corps est lu ICI, avant de rendre la main : sous ASGI le flux de
        # la requête n'est pas lisible depuis un autre fil une fois la
        # réponse commencée.
        _ = request.data, request.FILES
        # Une vue qui garde un état en session (`long_call_uses_session`) :
        # le cookie part avec les en-têtes, donc MAINTENANT — une fois le
        # flux commencé, il est trop tard pour en poser un. On crée la clé ici
        # et SessionMiddleware la renvoie ; le fil enregistre le contenu.
        session = getattr(request, "session", None)
        if getattr(self, "long_call_uses_session", False) and session is not None:
            if session.session_key is None:
                session.save()
            session.modified = True

        future = _pool().submit(_outcome, self, post, request, args, kwargs)
        logger.info("Appel long : fil soumis pour %s", request.path)
        response = StreamingHttpResponse(
            _events(future), content_type="text/event-stream; charset=utf-8"
        )
        response["Cache-Control"] = "no-cache"
        response["X-Accel-Buffering"] = "no"
        return response

    return wrapper
