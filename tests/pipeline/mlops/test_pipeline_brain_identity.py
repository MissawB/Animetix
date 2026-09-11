"""La couche `backend/pipeline/` signe ses appels au brain, comme l'adaptateur.

Le 2026-09-11, la premiere bascule IAM du service GPU a ete annulee au bout de
quatre minutes : `rlhf_pipeline.monitor_inference_health` a pris un 403 sur
`POST /generate`. Il construisait son propre `{"X-API-Key": ...}` et appelait
`safe_http_request` en direct, sans passer par `BrainAPIAdapter` -- donc sans
jeton d'identite. Six autres scripts faisaient de meme.

Ces tests verifient chaque appelant a l'endroit exact ou il a echoue : l'en-tete
`Authorization` doit arriver jusqu'a `safe_http_request`.
"""

from unittest.mock import MagicMock, patch

import pytest

JETON = "core.utils.cloud_run_identity.identity_token"


def _resp(status=200, payload=None):
    r = MagicMock()
    r.status_code = status
    r.json.return_value = payload or {}
    r.text = ""
    return r


@pytest.fixture
def env_brain(monkeypatch):
    monkeypatch.setenv("LLM_API_URL", "https://brain.example")
    monkeypatch.setenv("LLM_API_KEY", "cle")
    monkeypatch.setenv("K_SERVICE", "animetix-web")


def test_rlhf_health_ping_carries_the_identity_token(env_brain):
    """L'appel exact qui a pris le 403 en production."""
    from pipeline.mlops import rlhf_pipeline

    with (
        patch.object(rlhf_pipeline, "safe_http_request") as req,
        patch(JETON, return_value="jeton"),
    ):
        req.return_value = _resp(200)
        rlhf_pipeline.monitor_inference_health()

    headers = req.call_args.kwargs["headers"]
    assert headers["Authorization"] == "Bearer jeton"
    assert headers["X-API-Key"] == "cle", "la cle applicative doit survivre"


def test_rlhf_health_ping_still_works_without_a_token(env_brain):
    """Hors Cloud Run il n'y a pas de jeton : la cle seule, comme avant."""
    from pipeline.mlops import rlhf_pipeline

    with (
        patch.object(rlhf_pipeline, "safe_http_request") as req,
        patch(JETON, return_value=None),
    ):
        req.return_value = _resp(200)
        rlhf_pipeline.monitor_inference_health()

    headers = req.call_args.kwargs["headers"]
    assert "Authorization" not in headers
    assert headers["X-API-Key"] == "cle"
