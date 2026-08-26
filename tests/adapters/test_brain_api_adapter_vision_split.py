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


# --- la CLÉ suit la destination, pas seulement l'URL -------------------------
#
# Revue finale (2026-08-26) : la découpe portait sur l'URL seule. `_get_headers`
# ne portait qu'une clé, alimentée par `settings.LLM_API_KEY` -- donc les 28
# routes vision partaient vers BRAIN_API_URL avec la clé du LLM, que l'image
# brain (qui valide contre BRAIN_API_KEY) rejette en 401.
#
# Les tests ci-dessus n'ont rien vu parce qu'ils passaient UNE clé unique et
# n'assertaient JAMAIS les en-têtes réellement envoyés. Ceux-ci le font, avec
# deux clés distinctes : ils échouent si les deux destinations reçoivent la
# même.


@pytest.fixture
def dual_key_adapter():
    return BrainAPIAdapter(
        api_url="https://animetix-llm.example",
        api_key="llm-key",
        vision_api_url="https://brain.example",
        vision_api_key="brain-key",
    )


def _sent_headers(req):
    return req.call_args.kwargs["headers"]


def test_text_call_authenticates_with_the_llm_key(dual_key_adapter):
    with patch(MODULE) as req:
        req.return_value = _resp({"text": "hi", "usage": {}})
        dual_key_adapter.generate("prompt")
    assert _sent_headers(req)["X-API-Key"] == "llm-key"


def test_vision_call_authenticates_with_the_brain_key(dual_key_adapter):
    """Même instance que le test texte : c'est la ROUTE qui décide de la clé.
    Si les deux destinations recevaient la même, ce test échoue."""
    with patch(MODULE) as req:
        req.return_value = _resp({"embedding": [1.0, 2.0]})
        dual_key_adapter.get_image_embedding(b"data")
    assert _sent_headers(req)["X-API-Key"] == "brain-key"


def test_the_two_destinations_never_receive_the_same_key(dual_key_adapter):
    """Formulation directe de la panne : un seul en-tête pour deux services qui
    valident contre deux secrets = 401 sur toute la vision."""
    with patch(MODULE) as req:
        req.return_value = _resp({"text": "hi", "usage": {}})
        dual_key_adapter.generate("prompt")
        text_headers = dict(_sent_headers(req))
        req.return_value = _resp({"embedding": [1.0, 2.0]})
        dual_key_adapter.get_image_embedding(b"data")
        vision_headers = dict(_sent_headers(req))
    assert text_headers["X-API-Key"] != vision_headers["X-API-Key"]


def test_vision_api_key_defaults_to_api_key_when_not_supplied():
    """Symétrique de `vision_api_url` : les constructions existantes (une seule
    clé) gardent exactement le comportement d'avant."""
    single = BrainAPIAdapter(api_url="https://only.example", api_key="k")
    assert single.vision_api_key == "k"
    with patch(MODULE) as req:
        req.return_value = _resp({"embedding": [1.0, 2.0]})
        single.get_image_embedding(b"data")
    assert _sent_headers(req)["X-API-Key"] == "k"


def test_the_container_feeds_the_vision_key_from_the_brain_secret():
    """Le câblage compte autant que l'adaptateur : un `vision_api_key` jamais
    alimenté par le conteneur laisserait la prod sur la clé du LLM."""
    import pathlib

    source = (
        pathlib.Path(__file__).resolve().parents[2]
        / "backend"
        / "api"
        / "animetix"
        / "containers"
        / "inference.py"
    ).read_text(encoding="utf-8")
    assert "vision_api_key=settings.BRAIN_API_KEY" in source
