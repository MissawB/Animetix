"""Unit tests for TreeOfThoughtsSearchService.asolve_with_tree_of_thoughts_stream.

The streaming traversal is async (per-level asyncio.gather over agenerate); the
engine mock exposes an async ``agenerate`` returning an InferenceResponse (`.text`).
"""

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from core.domain.services.tree_of_thoughts_service import TreeOfThoughtsSearchService


def _resp(text):
    # main's generate() returns an object with a .text attribute
    return SimpleNamespace(text=text)


@pytest.mark.asyncio
async def test_asolve_with_tree_of_thoughts_stream_success():
    mock_engine = MagicMock()

    async def mock_agenerate(prompt, system_prompt=None):
        if "Génère l'étape suivante" in prompt:
            return _resp("Next thought step")
        if "Attribue une note de pertinence" in prompt:
            return _resp("0.8")
        if "Rédige la réponse finale" in prompt:
            return _resp("Final synthetic answer")
        return _resp("Default")

    mock_engine.agenerate = mock_agenerate
    service = TreeOfThoughtsSearchService(
        inference_engine=mock_engine, prompt_manager=MagicMock()
    )

    events = [
        e
        async for e in service.asolve_with_tree_of_thoughts_stream(
            query="test query", breadth=1, depth=1
        )
    ]

    assert events[0]["type"] == "node_created"
    assert events[0]["data"]["id"] == "root"
    assert events[0]["data"]["parent_id"] is None
    assert events[1]["type"] == "node_created"
    assert events[1]["data"]["id"] == "node_1_1"
    assert events[1]["data"]["text"] == "Next thought step"
    assert events[1]["data"]["is_pruned"] is False
    assert events[-1]["type"] == "final_answer"
    assert events[-1]["data"]["text"] == "Final synthetic answer"


@pytest.mark.asyncio
async def test_asolve_with_tree_of_thoughts_stream_pruning():
    mock_engine = MagicMock()

    async def mock_agenerate(prompt, system_prompt=None):
        if "Génère l'étape suivante" in prompt:
            return _resp("Unimportant thought")
        if "Attribue une note de pertinence" in prompt:
            return _resp("0.2")
        if "Rédige la réponse finale" in prompt:
            return _resp("Fallback answer")
        return _resp("Default")

    mock_engine.agenerate = mock_agenerate
    service = TreeOfThoughtsSearchService(
        inference_engine=mock_engine, prompt_manager=MagicMock()
    )

    events = [
        e
        async for e in service.asolve_with_tree_of_thoughts_stream(
            query="test query", breadth=1, depth=1
        )
    ]

    assert any(
        e["type"] == "node_created" and e["data"]["is_pruned"] is True for e in events
    )
    assert events[-1]["type"] == "final_answer"
    assert events[-1]["data"]["text"] == "Fallback answer"


@pytest.mark.asyncio
async def test_asolve_gather_preserves_order_multi_branch():
    """With breadth>1, the per-level gather must keep grid order so node IDs and
    parent_ids stay deterministic across concurrent branches."""
    mock_engine = MagicMock()

    async def mock_agenerate(prompt, system_prompt=None):
        if "Génère l'étape suivante" in prompt:
            return _resp("thought")
        if "Attribue une note de pertinence" in prompt:
            return _resp("0.9")  # all pass -> beam keeps both, in order
        if "Rédige la réponse finale" in prompt:
            return _resp("final")
        return _resp("x")

    mock_engine.agenerate = mock_agenerate
    service = TreeOfThoughtsSearchService(
        inference_engine=mock_engine, prompt_manager=MagicMock()
    )

    events = [
        e
        async for e in service.asolve_with_tree_of_thoughts_stream(
            query="q", breadth=2, depth=2
        )
    ]
    nodes = [e["data"] for e in events if e["type"] == "node_created"]
    ids = [n["id"] for n in nodes]
    assert ids == [
        "root",
        "node_1_1",
        "node_1_2",
        "node_2_3",
        "node_2_4",
        "node_2_5",
        "node_2_6",
    ]
    parents = {n["id"]: n["parent_id"] for n in nodes}
    assert parents["node_1_1"] == "root"
    assert parents["node_1_2"] == "root"
    assert parents["node_2_3"] == "node_1_1"
    assert parents["node_2_4"] == "node_1_1"
    assert parents["node_2_5"] == "node_1_2"
    assert parents["node_2_6"] == "node_1_2"


def test_tot_stream_route_and_view_wired():
    """Smoke test: the SSE route resolves and the view + service provider load."""
    from animetix.api.streams import ToTStreamView  # noqa: F401
    from animetix.containers import get_container
    from django.urls import reverse

    assert reverse("api_tot_stream").endswith("/stream/tot/")
    # The ToT service provider is registered (the view builds it lazily per request).
    assert callable(get_container().core.tree_of_thoughts_service)


@pytest.mark.asyncio
async def test_aevaluate_thought_node_parses_score():
    mock_engine = MagicMock()

    async def mock_agenerate(prompt, system_prompt=None):
        return _resp("0.85")

    mock_engine.agenerate = mock_agenerate
    service = TreeOfThoughtsSearchService(
        inference_engine=mock_engine, prompt_manager=MagicMock()
    )
    score = await service._aevaluate_thought_node("q", [], "thought")
    assert score == 0.85


@pytest.mark.asyncio
async def test_aevaluate_thought_node_fallback_on_unparsable():
    mock_engine = MagicMock()

    async def mock_agenerate(prompt, system_prompt=None):
        return _resp("not a number")

    mock_engine.agenerate = mock_agenerate
    service = TreeOfThoughtsSearchService(
        inference_engine=mock_engine, prompt_manager=MagicMock()
    )
    score = await service._aevaluate_thought_node("q", [], "thought")
    assert score == 0.8


@pytest.mark.asyncio
async def test_asolve_never_has_more_than_two_engine_calls_in_flight(monkeypatch):
    """Le brain ne sert qu'un appel à la fois (bail GPU, attente 300 s) : un
    niveau 3×3 lancé d'un coup faisait expirer les derniers appels. Au plus
    TOT_MAX_PARALLEL en vol, quelle que soit la largeur."""
    import asyncio

    from core.domain.services import tree_of_thoughts_service as mod

    monkeypatch.setattr(mod, "TOT_MAX_PARALLEL", 2)
    state = {"in_flight": 0, "peak": 0, "calls": 0}

    async def agenerate(prompt, system_prompt="", **kwargs):
        state["in_flight"] += 1
        state["calls"] += 1
        state["peak"] = max(state["peak"], state["in_flight"])
        await asyncio.sleep(0.01)
        state["in_flight"] -= 1
        return SimpleNamespace(
            text="0.9" if "score" in prompt.lower() else "une pensée"
        )

    engine = MagicMock()
    engine.agenerate = agenerate
    service = TreeOfThoughtsSearchService(
        inference_engine=engine, prompt_manager=MagicMock()
    )
    events = [
        e
        async for e in service.asolve_with_tree_of_thoughts_stream(
            "q", breadth=3, depth=1
        )
    ]

    assert any(e["type"] == "final_answer" for e in events)
    assert state["calls"] >= 6  # 3 pensées + 3 scores + synthèse
    assert state["peak"] <= 2
