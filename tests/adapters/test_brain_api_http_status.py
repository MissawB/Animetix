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
    # L'adaptateur retombe désormais sur LLM_API_URL/LLM_API_KEY, pas sur
    # BRAIN_API_URL/BRAIN_API_KEY (revue 1, 2026-08-26) -- voir
    # brain_api_adapter.py.
    monkeypatch.setenv("LLM_API_URL", "http://brain.internal")
    monkeypatch.setenv("LLM_API_KEY", "k")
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


def test_un_500_qui_porte_une_cle_moderation_n_est_pas_cru(adapter):
    """`moderate_content` etait le dernier appel HTTP hors de `_post`.

    Sans `raise_for_status`, un corps d'erreur — page de proxy, reponse
    degradee d'une passerelle — qui contient fortuitement une cle `moderation`
    etait servi comme un verdict. Un verdict de moderation decide si on bloque
    un utilisateur : le croire depuis une reponse 500 est la pire des issues.

    Le repli vers l'implementation de base reste attendu ; c'est le fait de
    faire CONFIANCE au corps d'un 500 qui doit disparaitre.
    """
    corps_trompeur = _response(
        500, {"moderation": {"is_safe": False, "reason": "corps 500"}}
    )
    with (
        patch(
            "adapters.inference.brain_api_adapter.safe_http_request",
            return_value=corps_trompeur,
        ),
        patch.object(
            BrainAPIAdapter,
            "generate_structured",
            return_value={"is_safe": True, "reason": "repli"},
        ),
    ):
        verdict = adapter.moderate_content("bonjour", ["spoiler"])

    assert verdict["reason"] != "corps 500"
    assert verdict["is_safe"] is True


def test_un_200_de_moderation_est_toujours_servi(adapter):
    ok = _response(200, {"moderation": {"is_safe": False, "reason": "spoiler"}})
    with patch(
        "adapters.inference.brain_api_adapter.safe_http_request", return_value=ok
    ):
        assert adapter.moderate_content("fin de l'arc", ["spoiler"]) == {
            "is_safe": False,
            "reason": "spoiler",
        }
