from unittest.mock import MagicMock

import pytest
from core.domain.entities.ai_schemas import StreamStep

from tests.helpers.agentic_rag_factory import build_test_agentic_rag_service


def _build_service(**overrides):
    deps = dict(
        inference_engine=MagicMock(),
        rag_service=MagicMock(),
        web_search=MagicMock(),
        prompt_manager=MagicMock(),
        llm_service=MagicMock(),
        workflow_orchestrator=MagicMock(),
        neo4j_manager=None,
        memory_service=None,
        semantic_cache=None,
        obs_service=None,
        xai_service=MagicMock(),
        semantic_router=MagicMock(),
        guardrail_service=None,
    )
    deps.update(overrides)
    service = build_test_agentic_rag_service(**deps)
    service.orchestrator = MagicMock()
    service.orchestrator.processors = {}
    service.semantic_router.classify = MagicMock(return_value="COMPLEX")
    service._assess_complexity = MagicMock(return_value=(0, 1))
    return service


def _aworkflow_writing(answer):
    async def _run(ctx, xai_collector=None):
        ctx.full_answer = answer
        yield StreamStep(type="token", content="hi ").model_dump()

    return _run


@pytest.mark.asyncio
async def test_aplan_and_solve_stream_complex_delegates():
    service = _build_service()
    service.orchestrator.arun_workflow.side_effect = _aworkflow_writing("answer")
    events = [e async for e in service.aplan_and_solve_stream("q", "Anime")]
    assert any(e["type"] == "token" for e in events)


@pytest.mark.asyncio
async def test_the_judge_cycle_cap_reaches_the_context_and_is_unlimited_by_default():
    """La vue en direct plafonne le Juge à un cycle (tranché le 2026-09-21) ;
    les jobs (benchmark de régression, red teaming) gardent la boucle entière.
    Le plafond voyage donc par un paramètre explicite, pas par un réglage
    global."""
    seen = {}

    async def _run(ctx, xai_collector=None):
        seen["cap"] = ctx.max_judge_cycles
        ctx.full_answer = "a"
        yield StreamStep(type="token", content="a").model_dump()

    service = _build_service()
    service.orchestrator.arun_workflow.side_effect = _run

    [e async for e in service.aplan_and_solve_stream("q", "Anime", max_judge_cycles=1)]
    assert seen["cap"] == 1

    [e async for e in service.aplan_and_solve_stream("q", "Anime")]
    assert seen["cap"] is None


@pytest.mark.asyncio
async def test_aplan_and_solve_stream_simple_routes_fallback():
    service = _build_service()
    service.semantic_router.classify = MagicMock(return_value="SIMPLE")
    service.orchestrator.arun_workflow.side_effect = _aworkflow_writing("simple")
    events = [e async for e in service.aplan_and_solve_stream("q", "Anime")]
    assert any(
        e["type"] == "thought" and "Semantic Router" in e["content"] for e in events
    )


def test_plan_and_solve_wrapper_drives_async_path():
    # The sync wrapper is a facade over the single async implementation: the
    # orchestrator mock only exposes arun_workflow — touching the retired sync
    # run_workflow would raise AttributeError.
    service = _build_service()

    async def _run(ctx, xai_collector=None):
        ctx.full_answer = "final"
        yield StreamStep(type="thought", content="[Synthesizer] go").model_dump()
        yield StreamStep(type="token", content="final").model_dump()

    service.orchestrator = MagicMock(spec=["arun_workflow", "processors"])
    service.orchestrator.processors = {}
    service.orchestrator.arun_workflow.side_effect = _run

    assert service.plan_and_solve("q", "Anime") == "final"


@pytest.mark.asyncio
async def test_aplan_and_solve_stream_guardrail_blocks():
    service = _build_service(guardrail_service=MagicMock())
    service.guardrail_service.validate_input = MagicMock(
        return_value={"is_safe": False, "reason": "blocked"}
    )
    events = [e async for e in service.aplan_and_solve_stream("q", "Anime")]
    assert any(e["type"] == "thought" and "Guardrail" in e["content"] for e in events)
    # The blocked reason is also streamed as token events (parity with sync).
    assert any(e["type"] == "token" for e in events)
