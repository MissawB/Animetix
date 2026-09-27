"""`think=False` : les classifications ne paient plus la réflexion cachée du 27B.

Mesuré le 2026-09-27 dans les journaux de llama-server : un appel JSON de
modération faisait DEUX tâches, ~110 jetons de réflexion libre (≈ 6 s) puis
~45 jetons de JSON contraint (≈ 2,5 s). `thinking_mode=False` n'a jamais rien
désactivé ; seule l'API native d'Ollama porte `think`.
"""

from unittest.mock import MagicMock, patch

import pytest
from adapters.inference.unified_inference_adapter import UnifiedInferenceAdapter
from core.domain.entities.ai_schemas import InferenceResponse
from core.domain.services.llm_service import LLMService
from core.domain.services.rag.agents.semantic_router import SemanticRouter

REQ = "adapters.inference.unified_inference_adapter.safe_http_request"


def _resp(payload, status=200):
    r = MagicMock()
    r.status_code = status
    r.json.return_value = payload
    if status >= 400:
        r.raise_for_status.side_effect = RuntimeError(f"HTTP {status}")
    else:
        r.raise_for_status.return_value = None
    return r


@pytest.fixture
def adapter(monkeypatch):
    monkeypatch.delenv("LLM_API_BASE", raising=False)
    return UnifiedInferenceAdapter(api_base="http://llm:11434/v1", model_name="m")


NATIVE = {
    "message": {"role": "assistant", "content": '{"is_safe": true}'},
    "prompt_eval_count": 120,
    "eval_count": 12,
}


def test_think_false_goes_through_the_native_api_without_thinking(adapter):
    with patch(REQ, return_value=_resp(NATIVE)) as req:
        res = adapter.generate("Q", "SYS", json_mode=True, think=False)
    method, url = req.call_args.args
    sent = req.call_args.kwargs["json"]
    assert url == "http://llm:11434/api/chat"
    assert sent["think"] is False
    assert sent["format"] == "json"
    assert sent["stream"] is False
    assert res.text == '{"is_safe": true}'
    assert res.metadata.usage["completion_tokens"] == 12


def test_without_think_the_openai_path_is_unchanged(adapter):
    with patch(REQ) as req:
        req.return_value = _resp({"choices": [{"message": {"content": "ok"}}]})
        adapter.generate("Q", "SYS", json_mode=True)
    assert req.call_args.args[1] == "http://llm:11434/v1/chat/completions"
    assert "think" not in req.call_args.kwargs["json"]


def test_a_failing_native_path_falls_back_to_the_openai_one(adapter):
    """Serveur non-Ollama, 404… : plus lent (avec réflexion), jamais absent."""
    with patch(
        REQ,
        side_effect=[
            _resp({}, status=404),
            _resp({"choices": [{"message": {"content": "repli"}}]}),
        ],
    ) as req:
        res = adapter.generate("Q", "SYS", json_mode=True, think=False)
    assert res.text == "repli"
    assert req.call_args_list[1].args[1] == "http://llm:11434/v1/chat/completions"


def test_moderation_on_the_brain_asks_for_no_thinking(adapter):
    """`/moderate` du brain passe par `moderate_content` : une classification."""
    with patch(REQ, return_value=_resp(NATIVE)) as req:
        verdict = adapter.moderate_content("bonjour", ["HATE"])
    assert req.call_args.kwargs["json"]["think"] is False
    assert verdict["is_safe"] is True


def test_llm_service_forwards_think_only_when_given():
    engine = MagicMock()
    engine.generate.return_value = InferenceResponse(text='{"decision": "SIMPLE"}')
    svc = LLMService(inference_engine=engine, prompt_manager=MagicMock())
    svc.generate("Q", "S", think=False)
    assert engine.generate.call_args.kwargs["think"] is False
    svc.generate("Q", "S")
    assert "think" not in engine.generate.call_args.kwargs


def test_the_semantic_router_asks_for_no_thinking():
    llm = MagicMock()
    llm.generate_structured.return_value = MagicMock(decision="SIMPLE", rationale="r")
    assert (
        SemanticRouter(llm, MagicMock()).classify("Qui a réalisé Akira ?") == "SIMPLE"
    )
    assert llm.generate_structured.call_args.kwargs["think"] is False
