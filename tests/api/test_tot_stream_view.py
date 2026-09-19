import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from animetix.api import streams as streams_mod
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
async def test_tot_async_stream_serializes_service_events():
    request = RequestFactory().get("/x", {"q": "why?", "breadth": "2", "depth": "1"})

    async def _agen(query, breadth, depth):
        yield {"type": "node_created", "data": {"id": "root", "parent_id": None}}
        yield {"type": "final_answer", "data": {"text": "ok"}}

    tot_service = MagicMock()
    tot_service.asolve_with_tree_of_thoughts_stream.side_effect = _agen

    with (
        patch.object(streams_mod, "check_rate_limit", new=AsyncMock(return_value=None)),
        patch.object(
            streams_mod, "_ensure_bx_or_402", new=AsyncMock(return_value=None)
        ),
        patch("animetix.api.billing.deduct_berrix") as deduct,
    ):
        request.auser = AsyncMock(return_value=MagicMock())
        view = streams_mod.ToTStreamView(tot_service=tot_service)
        resp = await view.get(request)
        events = await _sse_events(resp)

    assert any(
        e["type"] == "final_answer" and e["data"]["text"] == "ok" for e in events
    )
    assert not any(e.get("type") == "error" for e in events)
    deduct.assert_called_once()  # au final_answer, pas avant


@pytest.mark.asyncio
async def test_tot_async_stream_invalid_form_returns_400():
    request = RequestFactory().get("/x")  # missing q
    with patch.object(
        streams_mod, "check_rate_limit", new=AsyncMock(return_value=None)
    ):
        view = streams_mod.ToTStreamView(tot_service=MagicMock())
        resp = await view.get(request)
    assert resp.status_code == 400


@pytest.mark.asyncio
async def test_tot_stream_charges_nothing_when_the_service_fails_midway():
    """Le flux débitait avant de commencer (prod, 2026-09-19) : une quinzaine
    d'appels au 27B coupés en route restaient facturés."""
    from core.domain.entities.exceptions import RequestBudgetExceededError
    from core.utils.request_budget import remaining_seconds

    request = RequestFactory().get("/x", {"q": "why?", "breadth": "2", "depth": "1"})
    seen = {}

    async def _agen(query, breadth, depth):
        seen["budget"] = remaining_seconds()  # posé par le flux
        yield {"type": "node_created", "data": {"id": "root", "parent_id": None}}
        raise RequestBudgetExceededError("generate")

    tot_service = MagicMock()
    tot_service.asolve_with_tree_of_thoughts_stream.side_effect = _agen

    with (
        patch.object(streams_mod, "check_rate_limit", new=AsyncMock(return_value=None)),
        patch.object(
            streams_mod, "_ensure_bx_or_402", new=AsyncMock(return_value=None)
        ),
        patch("animetix.api.billing.deduct_berrix") as deduct,
    ):
        request.auser = AsyncMock(return_value=MagicMock())
        view = streams_mod.ToTStreamView(tot_service=tot_service)
        resp = await view.get(request)
        events = await _sse_events(resp)

    assert seen["budget"] is not None and seen["budget"] > 600
    assert any(e.get("type") == "error" for e in events)
    deduct.assert_not_called()


@pytest.mark.asyncio
async def test_tot_stream_refuses_before_starting_when_the_balance_is_short():
    from django.http import JsonResponse

    request = RequestFactory().get("/x", {"q": "why?"})
    tot_service = MagicMock()
    with (
        patch.object(streams_mod, "check_rate_limit", new=AsyncMock(return_value=None)),
        patch.object(
            streams_mod,
            "_ensure_bx_or_402",
            new=AsyncMock(return_value=JsonResponse({"error": "solde"}, status=402)),
        ),
    ):
        view = streams_mod.ToTStreamView(tot_service=tot_service)
        resp = await view.get(request)
    assert resp.status_code == 402
    tot_service.asolve_with_tree_of_thoughts_stream.assert_not_called()
