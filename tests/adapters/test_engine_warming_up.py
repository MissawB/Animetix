"""« Le moteur se réveille » traverse la chaîne avec son type.

Mesuré en prod le 2026-09-18 : le brain répond 503 `gpu_budget` (« flux :
attente du GPU dépassée (300 s) ») pendant que FLUX lit ses 34 Go depuis
gcsfuse (~12 min au premier appel). Avant, l'adaptateur laissait passer un
`HTTPStatusError` anonyme, le fallback le classait « CRASH », la vue rendait
« indisponible » — faux pour un moteur qui travaillait. Maintenant :
`EngineWarmingUpError` depuis l'adaptateur, préservée par le fallback, et les
capacités lourdes attendent `heavy_timeout` (240 s) plutôt que 60 s.
"""

from unittest.mock import patch

import httpx
import pytest
from adapters.inference.brain_api_adapter import BrainAPIAdapter
from adapters.inference.fallback_adapter import FallbackInferenceAdapter
from core.domain.entities.exceptions import EngineWarmingUpError
from core.domain.exceptions import InferenceError
from core.ports.inference_port import InferencePort


@pytest.fixture
def adapter(monkeypatch):
    monkeypatch.setenv("LLM_API_URL", "http://brain.internal")
    monkeypatch.setenv("LLM_API_KEY", "k")
    return BrainAPIAdapter()


def _response(status: int, payload: dict) -> httpx.Response:
    return httpx.Response(
        status_code=status,
        json=payload,
        request=httpx.Request("POST", "http://brain.internal/vision/manga/inpaint"),
    )


# --- l'adaptateur -------------------------------------------------------------


def test_a_gpu_budget_503_becomes_a_typed_warming_up_error(adapter):
    body = {
        "detail": {
            "error": "gpu_budget",
            "message": "flux : attente du GPU dépassée (300 s)",
        }
    }
    with patch(
        "adapters.inference.brain_api_adapter.safe_http_request",
        return_value=_response(503, body),
    ):
        with pytest.raises(EngineWarmingUpError) as exc:
            adapter.inpaint_text_bubbles(b"png", [{"text": "", "bbox": [0, 0, 1, 1]}])
    assert "attente du GPU" in str(exc.value)


def test_any_other_503_stays_a_plain_http_error(adapter):
    body = {"detail": "Internal server error"}
    with patch(
        "adapters.inference.brain_api_adapter.safe_http_request",
        return_value=_response(503, body),
    ):
        with pytest.raises(httpx.HTTPStatusError):
            adapter.inpaint_text_bubbles(b"png", [])


def test_heavy_capabilities_wait_heavy_timeout_not_request_timeout(adapter):
    # Une réponse par capacité : chacune lit sa propre clé.
    ok = _response(
        200,
        {"image_url_or_b64": "AAA=", "depth_b64": "AAA=", "video_url_or_b64": "AAA="},
    )
    with patch(
        "adapters.inference.brain_api_adapter.safe_http_request", return_value=ok
    ) as req:
        adapter.inpaint_text_bubbles(b"png", [])
        adapter.estimate_depth(b"png")
        adapter.transform_video_to_anime(b"mp4", "ufotable")
    timeouts = {call.kwargs["timeout"] for call in req.call_args_list}
    assert timeouts == {adapter.heavy_timeout}
    assert adapter.heavy_timeout == 840.0 > adapter.request_timeout


def test_heavy_timeout_is_tunable_without_a_deploy(monkeypatch):
    monkeypatch.setenv("LLM_API_URL", "http://brain.internal")
    monkeypatch.setenv("LLM_API_KEY", "k")
    monkeypatch.setenv("BRAIN_HEAVY_TIMEOUT_S", "290")
    assert BrainAPIAdapter().heavy_timeout == 290.0


# --- le fallback --------------------------------------------------------------


class _Warming(InferencePort):
    def __init__(self):
        super().__init__()

    def health_check(self):
        return {"status": "online"}

    def generate(self, prompt, system_prompt="sys", **kwargs):  # pragma: no cover
        raise NotImplementedError

    def stream_generate(
        self, prompt, system_prompt="sys", **kwargs
    ):  # pragma: no cover
        raise NotImplementedError

    def get_text_embedding(self, text):  # pragma: no cover
        raise NotImplementedError

    def inpaint_text_bubbles(self, image_data, bubbles):
        raise EngineWarmingUpError("flux : attente du GPU dépassée (300 s)")


class _Down(_Warming):
    def inpaint_text_bubbles(self, image_data, bubbles):
        raise RuntimeError("bolt dropped")


def test_fallback_keeps_the_warming_up_type_when_the_last_engine_was_loading():
    fb = FallbackInferenceAdapter([_Down(), _Warming()])
    with pytest.raises(EngineWarmingUpError):
        fb.inpaint_text_bubbles(b"png", [])


def test_fallback_still_raises_a_generic_error_when_nobody_was_loading():
    fb = FallbackInferenceAdapter([_Down()])
    with pytest.raises(InferenceError) as exc:
        fb.inpaint_text_bubbles(b"png", [])
    assert not isinstance(exc.value, EngineWarmingUpError)


# --- l'instance unique démarre : 429 « no available instance » ---------------


def _cold():
    return httpx.Response(
        429,
        text="The request was aborted because there was no available instance.",
        request=httpx.Request("POST", "http://brain.internal/vision/manga/process"),
    )


def test_a_cold_start_429_without_budget_is_a_warming_up_error(adapter):
    with patch(
        "adapters.inference.brain_api_adapter.safe_http_request", return_value=_cold()
    ) as req:
        with pytest.raises(EngineWarmingUpError) as exc:
            adapter.inpaint_text_bubbles(b"png", [])
    assert "démarre" in str(exc.value)
    assert req.call_count == 1  # aucun réessai sans budget


def test_a_cold_start_429_under_a_long_budget_is_retried_until_served(
    adapter, monkeypatch
):
    from adapters.inference import brain_api_adapter as mod
    from core.utils.request_budget import request_budget

    monkeypatch.setattr(mod, "COLD_START_RETRY_S", 0.0)
    ok = _response(200, {"image_url_or_b64": "AAA="})
    with patch(
        "adapters.inference.brain_api_adapter.safe_http_request",
        side_effect=[_cold(), _cold(), ok],
    ) as req:
        with request_budget(600):
            assert adapter.inpaint_text_bubbles(b"png", []) == "AAA="
    assert req.call_count == 3


def test_a_cold_start_429_with_a_budget_too_short_gives_up_typed(adapter, monkeypatch):
    from adapters.inference import brain_api_adapter as mod
    from core.utils.request_budget import request_budget

    monkeypatch.setattr(mod, "COLD_START_RETRY_S", 30.0)
    with patch(
        "adapters.inference.brain_api_adapter.safe_http_request", return_value=_cold()
    ):
        with request_budget(20):  # moins qu'un essai de plus
            with pytest.raises(EngineWarmingUpError):
                adapter.inpaint_text_bubbles(b"png", [])


def test_a_429_carrying_a_fastapi_detail_is_not_a_cold_start(adapter):
    body = {"detail": "throttled by the brain itself"}
    with patch(
        "adapters.inference.brain_api_adapter.safe_http_request",
        return_value=_response(429, body),
    ):
        with pytest.raises(httpx.HTTPStatusError):
            adapter.inpaint_text_bubbles(b"png", [])


def test_a_bare_429_with_any_text_is_a_cold_start(adapter):
    cold = httpx.Response(
        429,
        text="Rate exceeded.",
        request=httpx.Request("POST", "http://brain.internal/x"),
    )
    with patch(
        "adapters.inference.brain_api_adapter.safe_http_request", return_value=cold
    ):
        with pytest.raises(EngineWarmingUpError):
            adapter.inpaint_text_bubbles(b"png", [])
