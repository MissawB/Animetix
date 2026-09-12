"""Le bail VRAM : ce que LlmResident sait d'Ollama, puis le bail lui-même."""

from unittest.mock import MagicMock

from adapters.inference.gpu_budget import LlmResident


def _resp(payload, status=200):
    r = MagicMock()
    r.status_code = status
    r.json.return_value = payload
    r.raise_for_status = MagicMock()
    return r


def test_llm_resident_reads_ollama_ps_for_the_served_model():
    request = MagicMock(
        return_value=_resp(
            {"models": [{"name": "qwen2.5:7b-instruct", "size_vram": 5_000_000_000}]}
        )
    )
    llm = LlmResident(
        "http://localhost:11434/v1", "qwen2.5:7b-instruct", request=request
    )
    assert llm.is_loaded() is True
    assert request.call_args.args[:2] == ("GET", "http://localhost:11434/api/ps")


def test_llm_resident_is_not_loaded_when_ollama_lists_another_model():
    request = MagicMock(return_value=_resp({"models": [{"name": "llama3:latest"}]}))
    assert (
        LlmResident(
            "http://localhost:11434/v1", "qwen2.5:7b-instruct", request=request
        ).is_loaded()
        is False
    )


def test_llm_resident_unloads_with_keep_alive_zero():
    request = MagicMock(return_value=_resp({"done": True}))
    LlmResident(
        "http://localhost:11434/v1", "qwen2.5:7b-instruct", request=request
    ).unload()
    method, url = request.call_args.args[:2]
    assert (method, url) == ("POST", "http://localhost:11434/api/generate")
    assert request.call_args.kwargs["json"] == {
        "model": "qwen2.5:7b-instruct",
        "keep_alive": 0,
    }


def test_llm_resident_knows_its_cost():
    assert (
        LlmResident("http://x/v1", "qwen2.5:7b-instruct", request=MagicMock()).cost_mb
        == 5_000
    )
