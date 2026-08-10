"""Un brain qui répond 404 doit le dire, pas produire un KeyError fortuit.

`safe_http_request` rend la réponse telle quelle sans vérifier le code, et
`brain_api_adapter` n'appelait `raise_for_status()` nulle part : un 404 —
exactement ce que produisait le tag de modèle non baké en prod — traversait
jusqu'à `data["text"]`.

Ces tests montent de VRAIES `httpx.Response`. Un `Mock` rendrait un `Mock` sur
`raise_for_status()` sans jamais lever, et le garde-fou passerait pour vert
tout en étant inerte.
"""

from unittest.mock import patch

import httpx
import pytest
from adapters.inference.brain_api_adapter import BrainAPIAdapter


@pytest.fixture
def adapter(monkeypatch):
    monkeypatch.setenv("BRAIN_API_URL", "http://brain.internal")
    monkeypatch.setenv("BRAIN_API_KEY", "k")
    return BrainAPIAdapter()


def _response(status: int, payload: dict) -> httpx.Response:
    return httpx.Response(
        status_code=status,
        json=payload,
        request=httpx.Request("POST", "http://brain.internal/generate"),
    )


def test_a_404_raises_instead_of_producing_a_key_error(adapter):
    not_found = _response(404, {"detail": "model 'qwen3.5:9b' not found"})
    with patch(
        "adapters.inference.brain_api_adapter.safe_http_request",
        return_value=not_found,
    ):
        with pytest.raises(httpx.HTTPStatusError):
            adapter.generate("Q")


def test_a_404_on_an_embedding_raises_too(adapter):
    not_found = _response(404, {"detail": "nope"})
    with patch(
        "adapters.inference.brain_api_adapter.safe_http_request",
        return_value=not_found,
    ):
        with pytest.raises(httpx.HTTPStatusError):
            adapter.get_text_embedding("hi")


def test_a_500_raises(adapter):
    boom = _response(500, {"detail": "internal"})
    with patch(
        "adapters.inference.brain_api_adapter.safe_http_request", return_value=boom
    ):
        with pytest.raises(httpx.HTTPStatusError):
            adapter.classify_image(b"img", ["cat"])


def test_a_200_still_serves(adapter):
    ok = _response(200, {"labels": {"cat": 0.9}})
    with patch(
        "adapters.inference.brain_api_adapter.safe_http_request", return_value=ok
    ):
        assert adapter.classify_image(b"img", ["cat"]) == {"cat": 0.9}
