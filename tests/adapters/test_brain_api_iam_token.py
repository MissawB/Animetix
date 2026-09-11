"""`BrainAPIAdapter` signe ses appels avec un jeton d'identite Google.

Le service GPU `animetix-brain` accorde `run.invoker` a `allUsers` : n'importe
qui atteignant son URL peut demarrer un L4. Fermer cet acces suppose que les
appelants -- le web et les 9 jobs Cloud Run -- portent un jeton d'identite
signe par Google, en plus du `X-API-Key` applicatif qui, lui, reste.

Le piege que ces tests couvrent : `health_check` n'est PAS un `_post`, c'est un
`httpx.get` direct sans en-tetes. Sans lui, le basculement IAM le ferait passer
en 403, donc en « degraded », et l'adaptateur de repli cesserait de router vers
le brain -- une panne fonctionnelle sans aucune erreur visible.

Le cache, l'echec de recuperation et la garde « hors Cloud Run » sont testes
dans tests/core/utils/test_cloud_run_identity.py : le jeton est partage avec la
couche pipeline, il ne vit plus ici.
"""

from unittest.mock import MagicMock, patch

import pytest
from adapters.inference.brain_api_adapter import BrainAPIAdapter

REQUEST = "adapters.inference.brain_api_adapter.safe_http_request"
TOKEN = "adapters.inference.brain_api_adapter._identity_token"


def _resp(payload, status=200):
    r = MagicMock()
    r.status_code = status
    r.json.return_value = payload
    return r


@pytest.fixture
def adapter():
    return BrainAPIAdapter(
        api_url="https://llm.example",
        vision_api_url="https://brain.example",
        api_key="k",
    )


def test_headers_carry_the_identity_token(adapter):
    with patch(TOKEN, return_value="jeton-signe"):
        headers = adapter._get_headers()
    assert headers["Authorization"] == "Bearer jeton-signe"
    assert headers["X-API-Key"] == "k", "la cle applicative doit survivre"


def test_headers_omit_authorization_when_no_token_available(adapter):
    """En local il n'y a pas de serveur de metadonnees, et le brain local n'est
    pas protege par IAM : l'absence de jeton ne doit rien casser."""
    with patch(TOKEN, return_value=None):
        headers = adapter._get_headers()
    assert "Authorization" not in headers
    assert headers["X-API-Key"] == "k"


def test_text_call_signs_for_the_text_audience(adapter):
    with patch(REQUEST) as req, patch(TOKEN, return_value="t") as tok:
        req.return_value = _resp({"text": "hi", "usage": {}})
        adapter.generate("prompt")
    assert tok.call_args.args[0] == "https://llm.example"


def test_vision_call_signs_for_the_vision_audience(adapter):
    """L'audience suit la destination. Un jeton emis pour l'URL du texte est
    rejete par le service vision : Cloud Run valide l'audience."""
    with patch(REQUEST) as req, patch(TOKEN, return_value="t") as tok:
        req.return_value = _resp({"description": "x"})
        adapter.generate_image_description(b"img")
    assert tok.call_args.args[0] == "https://brain.example"


def test_health_check_sends_the_identity_token(adapter):
    """Le seul appel qui ne passe pas par `_post`, et donc le seul que des
    tests centres sur la generation laisseraient sans signature."""
    with patch("httpx.get") as get, patch(TOKEN, return_value="jeton-signe"):
        get.return_value = _resp({"status": "online"})
        adapter.health_check()
    assert get.call_args.kwargs["headers"]["Authorization"] == "Bearer jeton-signe"
