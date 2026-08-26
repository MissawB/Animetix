"""`BrainAPIAdapter` porte deux URL depuis l'extraction du LLM (2026-08-26).

`api_url` (texte : `/generate`, `/moderate`, `/v1/embeddings`) compose
`animetix-llm`. `vision_api_url` (vision/audio/3D/manga -- toutes les routes
de `BrainAPICapabilitiesMixin`, qui n'a pas bougé) reste sur `animetix-brain`.
Repointer l'adaptateur en bloc sur `LLM_API_URL` aurait envoyé toute la vision
vers un service qui ne sert aucune de ces routes -- exactement ce que la
découpe devait préserver.
"""

from unittest.mock import MagicMock, patch

import pytest
from adapters.inference.brain_api_adapter import BrainAPIAdapter

MODULE = "adapters.inference.brain_api_adapter.safe_http_request"


def _resp(payload, status=200):
    r = MagicMock()
    r.status_code = status
    r.json.return_value = payload
    return r


@pytest.fixture
def adapter():
    return BrainAPIAdapter(
        api_url="https://animetix-llm.example",
        vision_api_url="https://brain.example",
        api_key="k",
    )


def test_text_call_composes_the_llm_url(adapter):
    with patch(MODULE) as req:
        req.return_value = _resp({"text": "hi", "usage": {}})
        adapter.generate("prompt")
    assert req.call_args.args[1] == "https://animetix-llm.example/generate"


def test_vision_call_composes_the_brain_url_on_the_same_instance(adapter):
    """Même instance que le test texte ci-dessus : la découpe se fait par
    route, pas par adaptateur séparé."""
    with patch(MODULE) as req:
        req.return_value = _resp({"embedding": [1.0, 2.0]})
        adapter.get_image_embedding(b"data")
    assert req.call_args.args[1] == "https://brain.example/vision/embedding"


def test_vision_api_url_defaults_to_api_url_when_not_supplied():
    """Constructions existantes (aucun `vision_api_url` passé) : le repli
    préserve le comportement d'avant ce correctif, rien ne casse."""
    only_text = BrainAPIAdapter(api_url="https://only.example", api_key="k")
    assert only_text.vision_api_url == "https://only.example"
    with patch(MODULE) as req:
        req.return_value = _resp({"embedding": [1.0, 2.0]})
        only_text.get_image_embedding(b"data")
    assert req.call_args.args[1] == "https://only.example/vision/embedding"
