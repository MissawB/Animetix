"""Unit tests for the shared SSE async helper."""

import asyncio
import json
from unittest.mock import patch

import pytest
from animetix.api import sse
from django.test import RequestFactory
from django_ratelimit.exceptions import Ratelimited


async def _collect(response):
    out = []
    async for chunk in response.streaming_content:
        out.append(chunk.decode("utf-8") if isinstance(chunk, bytes) else chunk)
    return "".join(out)


@pytest.mark.asyncio
async def test_sse_stream_response_serializes_events():
    async def events():
        yield {"type": "thought", "content": "a"}
        yield {"type": "result", "content": [1, 2]}

    resp = sse.sse_stream_response(events())
    body = await _collect(resp)
    assert 'data: {"type": "thought", "content": "a"}\n\n' in body
    assert '"result"' in body
    assert resp["content-type"] == "text/event-stream"
    assert resp["Cache-Control"] == "no-cache"


@pytest.mark.asyncio
async def test_sse_stream_response_error_fallback():
    async def events():
        yield {"type": "thought", "content": "a"}
        raise RuntimeError("boom")

    resp = sse.sse_stream_response(events())
    body = await _collect(resp)
    frames = [
        json.loads(line[len("data: ") :])
        for line in body.splitlines()
        if line.startswith("data: ")
    ]
    assert frames[0] == {"type": "thought", "content": "a"}
    assert frames[-1] == {"type": "error", "content": "boom"}


@pytest.mark.asyncio
async def test_check_rate_limit_raises_when_limited():
    request = RequestFactory().get("/x")
    with patch.object(sse, "is_ratelimited", return_value=True):
        with pytest.raises(Ratelimited):
            await sse.check_rate_limit(request, "g")


@pytest.mark.asyncio
async def test_check_rate_limit_passes_when_not_limited():
    request = RequestFactory().get("/x")
    with patch.object(sse, "is_ratelimited", return_value=False):
        await sse.check_rate_limit(request, "g")  # ne lève pas


# --- Battement de cœur ------------------------------------------------------
#
# Mesuré en prod le 2026-09-19/20 : derrière Cloudflare (animetix.xyz → Worker →
# Cloud Run), un flux SSE meurt en 524 quand l'origine reste 100 s sans envoyer
# un octet — avant le premier événement (garde-fou + routeur + complexité sur
# un brain qui vient de recharger son 27B) comme entre deux événements (une
# recherche longue). Le visiteur voit une page vide sans erreur. Le flux émet
# donc un commentaire SSE (`: keepalive`) dès l'ouverture puis à chaque silence,
# que EventSource comme `useSSE` ignorent — sans jamais annuler l'attente de
# l'événement suivant (annuler = tuer l'appel LLM en cours).


@pytest.mark.asyncio
async def test_a_silent_stream_still_sends_keepalive_comments():
    async def slow():
        await asyncio.sleep(0.12)
        yield {"type": "token", "content": "x"}

    resp = sse.sse_stream_response(slow(), keepalive_s=0.03)
    body = await _collect(resp)
    frames = [f for f in body.split("\n\n") if f]
    assert frames[0] == ": keepalive", "un octet part dès l'ouverture"
    assert frames.count(": keepalive") >= 3
    assert frames[-1] == 'data: {"type": "token", "content": "x"}'


@pytest.mark.asyncio
async def test_a_fast_stream_gets_only_the_opening_keepalive():
    async def fast():
        yield {"type": "a", "content": 1}
        yield {"type": "b", "content": 2}

    resp = sse.sse_stream_response(fast(), keepalive_s=5)
    body = await _collect(resp)
    frames = [f for f in body.split("\n\n") if f]
    assert frames.count(": keepalive") == 1
    assert frames[1:] == [
        'data: {"type": "a", "content": 1}',
        'data: {"type": "b", "content": 2}',
    ]


@pytest.mark.asyncio
async def test_keepalive_never_cancels_the_pending_event():
    """Un `wait_for` annulerait la coroutine en attente ; ici l'attente survit
    aux battements et l'événement arrive intact."""
    started = asyncio.Event()

    async def one_long_step():
        started.set()
        await asyncio.sleep(0.1)
        yield {"type": "done", "content": "intact"}

    resp = sse.sse_stream_response(one_long_step(), keepalive_s=0.02)
    body = await _collect(resp)
    assert '"intact"' in body
    assert body.count("keepalive") >= 3
