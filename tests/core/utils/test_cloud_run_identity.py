"""Le jeton d'identite Google pour appeler un service Cloud Run ferme.

Un seul module pour tous les appelants du brain -- l'adaptateur ET la couche
`backend/pipeline/`, qui l'appelle avec ses propres clients HTTP. Le 2026-09-11,
la premiere bascule IAM a ete annulee au bout de quatre minutes parce que
seul l'adaptateur portait le jeton : `rlhf_pipeline.py` a pris un 403.
"""

from types import SimpleNamespace
from unittest.mock import patch

import pytest
from core.utils import cloud_run_identity as mod


@pytest.fixture(autouse=True)
def _sur_cloud_run(monkeypatch):
    """Purge le cache (etat de module) et place le cas « sur Cloud Run » par
    defaut. Le test du cas contraire retire la variable explicitement."""
    monkeypatch.setenv("K_SERVICE", "animetix-web")
    mod._TOKEN_CACHE.clear()
    yield
    mod._TOKEN_CACHE.clear()


# --- brain_headers : la seule fonction que les appelants doivent utiliser ---


def test_brain_headers_carry_key_and_token():
    with patch.object(mod, "identity_token", return_value="jeton"):
        h = mod.brain_headers("cle", "https://brain.example")
    assert h == {"X-API-Key": "cle", "Authorization": "Bearer jeton"}


def test_brain_headers_without_token_keep_only_the_key():
    """En local, pas de serveur de metadonnees : le brain local n'est pas
    protege par IAM, la cle suffit."""
    with patch.object(mod, "identity_token", return_value=None):
        h = mod.brain_headers("cle", "https://brain.example")
    assert h == {"X-API-Key": "cle"}


def test_brain_headers_without_key_still_carry_the_token():
    with patch.object(mod, "identity_token", return_value="jeton"):
        h = mod.brain_headers(None, "https://brain.example")
    assert h == {"Authorization": "Bearer jeton"}


def test_brain_headers_audience_is_the_service_root_not_the_route():
    """Cloud Run valide l'audience contre l'URL du service. Un appelant qui
    passe `.../generate` doit obtenir un jeton pour la racine du service."""
    with patch.object(mod, "identity_token", return_value="jeton") as tok:
        mod.brain_headers("cle", "https://brain.example/generate")
    assert tok.call_args.args[0] == "https://brain.example"


# --- identity_token : cache, echec, garde ---


def test_identity_token_is_fetched_once_per_audience():
    with patch.object(mod, "_fetch_id_token", return_value="t") as fetch:
        mod.identity_token("https://a.example")
        mod.identity_token("https://a.example")
        mod.identity_token("https://b.example")
    assert fetch.call_count == 2


def test_a_failed_fetch_returns_none_and_is_cached_briefly():
    with patch.object(
        mod, "_fetch_id_token", side_effect=RuntimeError("boom")
    ) as fetch:
        assert mod.identity_token("https://a.example") is None
        assert mod.identity_token("https://a.example") is None
    assert fetch.call_count == 1


def test_a_failed_fetch_expires_quickly(monkeypatch):
    horloge = {"t": 1000.0}
    monkeypatch.setattr(mod, "time", SimpleNamespace(time=lambda: horloge["t"]))
    with patch.object(mod, "_fetch_id_token", side_effect=RuntimeError("boom")):
        mod.identity_token("https://a.example")
    horloge["t"] += mod._NEGATIVE_TTL_SECONDS + 1
    with patch.object(mod, "_fetch_id_token", return_value="t") as fetch:
        assert mod.identity_token("https://a.example") == "t"
    assert fetch.call_count == 1


def test_no_token_is_attempted_outside_cloud_run(monkeypatch):
    monkeypatch.delenv("K_SERVICE", raising=False)
    monkeypatch.delenv("CLOUD_RUN_JOB", raising=False)
    with patch.object(mod, "_fetch_id_token") as fetch:
        assert mod.identity_token("https://a.example") is None
    fetch.assert_not_called()


def test_token_is_attempted_on_a_cloud_run_job(monkeypatch):
    """Les jobs sont les appelants qui ont pris le 403 : `CLOUD_RUN_JOB`, pas
    `K_SERVICE`, est la variable qu'ils portent."""
    monkeypatch.delenv("K_SERVICE", raising=False)
    monkeypatch.setenv("CLOUD_RUN_JOB", "animetix-health-monitoring")
    with patch.object(mod, "_fetch_id_token", return_value="t") as fetch:
        assert mod.identity_token("https://a.example") == "t"
    fetch.assert_called_once()
