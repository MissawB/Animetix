from unittest.mock import MagicMock, patch

import pytest
from adapters.inference.brain_api_adapter import BrainAPIAdapter
from core.domain.entities.ai_schemas import InferenceResponse


@pytest.fixture
def brain_adapter():
    return BrainAPIAdapter(api_url="http://brain-api:5000", api_key="dev-secret-key")


def test_generate_returns_inference_response(brain_adapter):
    mock_response_data = {
        "text": "Hello world",
        "usage": {"prompt_tokens": 5, "completion_tokens": 2},
        "thinking": "Thinking about hello",
    }

    with patch(
        "adapters.inference.brain_api_adapter.safe_http_request"
    ) as mock_request:
        mock_res = MagicMock()
        mock_res.json.return_value = mock_response_data
        mock_res.status_code = 200
        mock_request.return_value = mock_res

        response = brain_adapter.generate("Hi")

        assert isinstance(response, InferenceResponse)
        assert response.text == "Hello world"

        # Vérification de l'envoi de la clé d'API
        args, kwargs = mock_request.call_args
        assert "headers" in kwargs
        assert kwargs["headers"] == {"X-API-Key": "dev-secret-key"}


def test_generate_with_logprobs(brain_adapter):
    mock_response_data = {
        "text": "Hello world",
        "usage": {"prompt_tokens": 5, "completion_tokens": 2},
        "logprobs": [
            {"token": "Hello", "logprob": -0.1},
            {"token": " world", "logprob": -0.05},
        ],
    }

    with patch(
        "adapters.inference.brain_api_adapter.safe_http_request"
    ) as mock_request:
        mock_res = MagicMock()
        mock_res.json.return_value = mock_response_data
        mock_res.status_code = 200
        mock_request.return_value = mock_res

        response = brain_adapter.generate("Hi", include_logprobs=True)

        assert isinstance(response, InferenceResponse)
        assert len(response.metadata.logprobs) == 2
        assert response.metadata.logprobs[0].token == "Hello"
        assert response.metadata.logprobs[0].logprob == -0.1
        assert response.metadata.logprobs[1].token == " world"
        assert response.metadata.logprobs[1].logprob == -0.05


def test_stream_generate_yields_inference_response(brain_adapter):
    with patch("adapters.inference.brain_api_adapter.httpx.stream") as mock_stream:
        mock_res = MagicMock()
        mock_res.iter_text.return_value = ["Hello world"]
        mock_res.status_code = 200
        mock_stream.return_value.__enter__.return_value = mock_res

        generator = brain_adapter.stream_generate("Hi")
        response = next(generator)

        assert isinstance(response, InferenceResponse)
        assert response.text == "Hello world"


# --- Suivis de la revue de l'étage SLM (2026-09-20) --------------------------


def test_the_pinned_role_model_wins_over_a_caller_supplied_model():
    """Le garde-fou est épinglé sur `qwen2.5:7b-instruct` par construction du
    conteneur ; un `model=` glissé par un appelant ne doit pas pouvoir dérouter
    la modération vers un autre tag."""
    adapter = BrainAPIAdapter(
        api_url="http://brain-api:5000", api_key="k", model="qwen2.5:7b-instruct"
    )
    with patch("adapters.inference.brain_api_adapter.safe_http_request") as req:
        res = MagicMock()
        res.json.return_value = {"text": "ok"}
        res.status_code = 200
        req.return_value = res
        adapter.generate("Hi", model="otaku-qwen3.8:27b")

    assert req.call_args.kwargs["json"]["model"] == "qwen2.5:7b-instruct"


def test_without_a_pin_the_caller_model_passes_through():
    adapter = BrainAPIAdapter(api_url="http://brain-api:5000", api_key="k")
    with patch("adapters.inference.brain_api_adapter.safe_http_request") as req:
        res = MagicMock()
        res.json.return_value = {"text": "ok"}
        res.status_code = 200
        req.return_value = res
        adapter.generate("Hi", model="small:1.5b")

    assert req.call_args.kwargs["json"]["model"] == "small:1.5b"


def test_a_degraded_remote_engine_says_why_in_the_health_payload(brain_adapter):
    """La branche « joignable mais dégradé » sortait l'adaptateur de la rotation
    sans un `error` qui dise pourquoi : un tableau de bord n'y voyait qu'un
    statut."""
    with patch("adapters.inference.brain_api_adapter.httpx.get") as get:
        res = MagicMock()
        res.json.return_value = {"status": "degraded", "engine": "Ollama/Unified"}
        res.status_code = 200
        get.return_value = res
        health = brain_adapter.health_check()

    assert health["status"] == "degraded"
    assert "degraded" in health.get("error", "")
    assert "remote_status" not in health
