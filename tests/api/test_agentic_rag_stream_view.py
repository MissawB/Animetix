import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from animetix.api import streams as streams_mod
from django.contrib.auth.models import AnonymousUser
from django.test import RequestFactory


async def _sse_events(response):
    events = []
    async for chunk in response.streaming_content:
        text = chunk.decode("utf-8") if isinstance(chunk, bytes) else chunk
        for line in text.splitlines():
            line = line.strip()
            if line.startswith("data: "):
                events.append(json.loads(line[len("data: ") :]))
    return events


@pytest.mark.asyncio
async def test_agentic_rag_async_stream_serializes_events():
    request = RequestFactory().get("/x", {"q": "why?"})
    request.auser = AsyncMock(return_value=AnonymousUser())

    session = MagicMock()
    session.get_current_mode.return_value = "Anime"
    session.get.return_value = "Français"

    async def _agen(query, media_type, user_id=None, language="Français", **kw):
        yield {"type": "thought", "content": "..."}
        yield {"type": "token", "content": "hi"}

    agent = MagicMock()
    agent.aplan_and_solve_stream.side_effect = _agen

    with (
        patch.object(streams_mod, "check_rate_limit", new=AsyncMock(return_value=None)),
        patch.object(
            streams_mod, "_ensure_bx_or_402", new=AsyncMock(return_value=None)
        ),
        patch("animetix.api.billing.deduct_berrix"),
        patch.object(streams_mod, "get_session_service", return_value=session),
    ):
        view = streams_mod.AgenticRAGStreamView(agentic_rag=agent)
        resp = await view.get(request)
        events = await _sse_events(resp)

    assert any(e["type"] == "token" and e["content"] == "hi" for e in events)
    assert not any(e.get("type") == "error" for e in events)


@pytest.mark.asyncio
async def test_agentic_rag_async_stream_no_query_returns_400():
    request = RequestFactory().get("/x")  # no q
    with patch.object(
        streams_mod, "check_rate_limit", new=AsyncMock(return_value=None)
    ):
        view = streams_mod.AgenticRAGStreamView(agentic_rag=MagicMock())
        resp = await view.get(request)
    assert resp.status_code == 400


# --- Facturation à la première réponse, pas à l'entrée ---------------------
#
# Vu en prod le 2026-09-19 : le brain chargeait encore son 27B, le Planner puis
# le repli ont échoué, l'orchestrateur a rendu deux pensées « [Recovery] … » et
# aucun jeton — et le visiteur avait déjà payé 6 Bx pour une page vide. Tree of
# Thoughts débite déjà à l'arrivée de sa réponse ; Expert Nexus fait pareil :
# contrôle du solde à l'entrée (402 sans écriture), débit au premier `token`,
# et un événement `error` explicite quand le flux se termine sans réponse.


def _view_with(agen):
    agent = MagicMock()
    agent.aplan_and_solve_stream.side_effect = agen
    return streams_mod.AgenticRAGStreamView(agentic_rag=agent)


def _authed_request():
    request = RequestFactory().get("/x", {"q": "why?"})
    user = MagicMock()
    user.is_authenticated = True
    user.id = 7
    request.auser = AsyncMock(return_value=user)
    return request, user


def _session():
    session = MagicMock()
    session.get_current_mode.return_value = "Anime"
    session.get.return_value = "Français"
    return session


@pytest.mark.asyncio
async def test_agentic_rag_bills_once_at_the_first_answer_token():
    request, user = _authed_request()
    seen = []

    async def _agen(query, media_type, user_id=None, language="Français", **kw):
        seen.append("thought")
        yield {"type": "thought", "content": "[Planner] ..."}
        seen.append("token")
        yield {"type": "token", "content": "Satoshi "}
        seen.append("token")
        yield {"type": "token", "content": "Kon."}

    with (
        patch.object(streams_mod, "check_rate_limit", new=AsyncMock(return_value=None)),
        patch.object(
            streams_mod, "_ensure_bx_or_402", new=AsyncMock(return_value=None)
        ),
        patch(
            "animetix.api.billing.deduct_berrix",
            side_effect=lambda u, c, label: seen.append(("deduct", u)),
        ),
        patch.object(streams_mod, "get_session_service", return_value=_session()),
    ):
        resp = await _view_with(_agen).get(request)
        events = await _sse_events(resp)

    # Le débit tombe APRÈS la pensée et au premier jeton, une seule fois.
    assert seen == ["thought", "token", ("deduct", user), "token"]
    assert [e["type"] for e in events] == ["thought", "token", "token"]


@pytest.mark.asyncio
async def test_agentic_rag_charges_nothing_and_says_so_when_no_answer_comes():
    request, _ = _authed_request()
    seen = []

    async def _agen(query, media_type, user_id=None, language="Français", **kw):
        yield {"type": "thought", "content": "[Planner] Établissement du plan..."}
        yield {
            "type": "thought",
            "content": "[Recovery] Échec critique du fallback : Generation: le brain charge encore son modèle",
        }

    with (
        patch.object(streams_mod, "check_rate_limit", new=AsyncMock(return_value=None)),
        patch.object(
            streams_mod, "_ensure_bx_or_402", new=AsyncMock(return_value=None)
        ),
        patch(
            "animetix.api.billing.deduct_berrix",
            side_effect=lambda u, c, label: seen.append(u),
        ),
        patch.object(streams_mod, "get_session_service", return_value=_session()),
    ):
        resp = await _view_with(_agen).get(request)
        events = await _sse_events(resp)

    assert seen == [], "rien n'est débité sans réponse"
    assert events[-1]["type"] == "error"
    assert "le brain charge encore son modèle" in events[-1]["content"]
    assert "débité" in events[-1]["content"]


@pytest.mark.asyncio
async def test_agentic_rag_refuses_before_streaming_when_the_balance_is_short():
    request, _ = _authed_request()
    from django.http import JsonResponse

    refusal = JsonResponse({"error": "Solde insuffisant"}, status=402)
    agent = MagicMock()
    with (
        patch.object(streams_mod, "check_rate_limit", new=AsyncMock(return_value=None)),
        patch.object(
            streams_mod, "_ensure_bx_or_402", new=AsyncMock(return_value=refusal)
        ),
        patch.object(streams_mod, "get_session_service", return_value=_session()),
    ):
        resp = await streams_mod.AgenticRAGStreamView(agentic_rag=agent).get(request)

    assert resp.status_code == 402
    agent.aplan_and_solve_stream.assert_not_called()


@pytest.mark.asyncio
async def test_agentic_rag_streams_under_the_long_call_budget():
    """Le Juge lit `remaining_seconds()` pour livrer la réponse en main quand
    un nouveau cycle n'aurait pas le temps de finir : le flux doit donc tourner
    sous un budget, celui de l'appel long (840 s < 900 s du service)."""
    from core.utils.request_budget import remaining_seconds

    request, _ = _authed_request()
    seen = {}

    async def _agen(query, media_type, user_id=None, language="Français", **kw):
        seen["left"] = remaining_seconds()
        yield {"type": "token", "content": "x"}

    with (
        patch.object(streams_mod, "check_rate_limit", new=AsyncMock(return_value=None)),
        patch.object(
            streams_mod, "_ensure_bx_or_402", new=AsyncMock(return_value=None)
        ),
        patch("animetix.api.billing.deduct_berrix"),
        patch.object(streams_mod, "get_session_service", return_value=_session()),
    ):
        resp = await _view_with(_agen).get(request)
        await _sse_events(resp)

    assert seen["left"] is not None and 0 < seen["left"] <= 840


@pytest.mark.asyncio
async def test_agentic_rag_live_stream_caps_the_judge_to_one_cycle():
    """Tranché le 2026-09-21 : en direct, un seul cycle Juge. Une question
    « score 2 » coûte ici 10 à 15 min avec deux cycles ; le visiteur reçoit la
    première rédaction vers la 6e minute. Les jobs, eux, appellent le service
    sans ce plafond."""
    request, _ = _authed_request()
    seen = {}

    async def _agen(query, media_type, user_id=None, language="Français", **kw):
        seen.update(kw)
        yield {"type": "token", "content": "x"}

    with (
        patch.object(streams_mod, "check_rate_limit", new=AsyncMock(return_value=None)),
        patch.object(
            streams_mod, "_ensure_bx_or_402", new=AsyncMock(return_value=None)
        ),
        patch("animetix.api.billing.deduct_berrix"),
        patch.object(streams_mod, "get_session_service", return_value=_session()),
    ):
        resp = await _view_with(_agen).get(request)
        await _sse_events(resp)

    assert seen.get("max_judge_cycles") == 1
