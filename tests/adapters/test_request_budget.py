"""Le budget de temps d'une requête traverse les adaptateurs avec son type.

Mesuré en prod le 2026-09-18 : Tree-of-Thoughts coupé deux fois à 300 s par
Cloud Run, le contrefactuel facturé 10 Bx après la coupure. Ici : un appel HTTP
ne peut pas attendre plus que ce qu'il reste au budget ; un budget épuisé lève
`RequestBudgetExceededError` AVANT d'essayer un moteur ; et ni la chaîne de
repli ni la boucle `generate` ne rabattent ce type en « CRASH » anonyme.
"""

from unittest.mock import patch

import httpx
import pytest
from adapters.inference.brain_api_adapter import BrainAPIAdapter
from adapters.inference.fallback_adapter import FallbackInferenceAdapter
from core.domain.entities.ai_schemas import InferenceResponse
from core.domain.entities.exceptions import (
    EngineWarmingUpError,
    RequestBudgetExceededError,
)
from core.ports.inference_port import InferencePort
from core.utils.request_budget import (
    bounded_timeout,
    check_budget,
    remaining_seconds,
    request_budget,
)

# --- l'utilitaire ----------------------------------------------------------


def test_no_budget_means_no_change():
    assert remaining_seconds() is None
    assert bounded_timeout(240.0) == 240.0
    check_budget("libre")  # ne lève pas


def test_a_budget_bounds_the_timeout_and_raises_once_spent():
    with request_budget(30) as budget:
        assert budget == 30
        assert 0 < remaining_seconds() <= 30
        assert bounded_timeout(240.0) <= 30
    assert remaining_seconds() is None  # rétabli en sortie

    with request_budget(0):
        with pytest.raises(RequestBudgetExceededError):
            check_budget("chaîne")


def test_the_default_budget_is_tunable_without_a_deploy(monkeypatch):
    monkeypatch.setenv("LAB_REQUEST_BUDGET_S", "45")
    with request_budget() as budget:
        assert budget == 45.0


# --- l'adaptateur brain ------------------------------------------------------


@pytest.fixture
def adapter(monkeypatch):
    monkeypatch.setenv("LLM_API_URL", "http://brain.internal")
    monkeypatch.setenv("LLM_API_KEY", "k")
    return BrainAPIAdapter()


def _ok():
    return httpx.Response(
        200,
        json={"image_url_or_b64": "AAA="},
        request=httpx.Request("POST", "http://brain.internal/x"),
    )


def test_brain_calls_never_wait_longer_than_the_budget(adapter):
    with patch(
        "adapters.inference.brain_api_adapter.safe_http_request", return_value=_ok()
    ) as req:
        with request_budget(20):
            adapter.inpaint_text_bubbles(b"png", [])
    assert req.call_args.kwargs["timeout"] <= 20  # et non heavy_timeout (240)


def test_brain_refuses_to_call_when_the_budget_is_spent(adapter):
    with patch(
        "adapters.inference.brain_api_adapter.safe_http_request", return_value=_ok()
    ) as req:
        with request_budget(0):
            with pytest.raises(RequestBudgetExceededError):
                adapter.inpaint_text_bubbles(b"png", [])
    req.assert_not_called()


# --- le repli ----------------------------------------------------------------


class _Engine(InferencePort):
    def __init__(self):
        super().__init__()

    def health_check(self):
        return {"status": "online"}

    def generate(self, prompt, system_prompt="sys", **kwargs):
        return InferenceResponse(text="ok")

    def stream_generate(
        self, prompt, system_prompt="sys", **kwargs
    ):  # pragma: no cover
        raise NotImplementedError

    def get_text_embedding(self, text):  # pragma: no cover
        raise NotImplementedError

    def inpaint_text_bubbles(self, image_data, bubbles):
        return b"cleaned"


class _Down(_Engine):
    def generate(self, prompt, system_prompt="sys", **kwargs):
        raise RuntimeError("bolt dropped")

    def inpaint_text_bubbles(self, image_data, bubbles):
        raise RuntimeError("bolt dropped")


class _Warming(_Engine):
    def generate(self, prompt, system_prompt="sys", **kwargs):
        raise EngineWarmingUpError("llm : attente du GPU dépassée (300 s)")


def test_fallback_stops_before_trying_another_engine_when_spent():
    second = _Engine()
    fb = FallbackInferenceAdapter([_Down(), second])
    with request_budget(0):
        with pytest.raises(RequestBudgetExceededError):
            fb.inpaint_text_bubbles(b"png", [])


def test_fallback_serves_normally_inside_the_budget():
    fb = FallbackInferenceAdapter([_Down(), _Engine()])
    with request_budget(60):
        assert fb.inpaint_text_bubbles(b"png", []) == b"cleaned"


def test_generate_loop_keeps_the_warming_up_type():
    fb = FallbackInferenceAdapter([_Down(), _Warming()])
    with pytest.raises(EngineWarmingUpError):
        fb.generate("prompt")


def test_generate_loop_stops_when_the_budget_is_spent():
    fb = FallbackInferenceAdapter([_Engine()])
    with request_budget(0):
        with pytest.raises(RequestBudgetExceededError):
            fb.generate("prompt")
