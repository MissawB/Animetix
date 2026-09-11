"""`BrainAPIAdapter` signe ses appels avec un jeton d'identite Google.

Le service GPU `animetix-brain` accorde `run.invoker` a `allUsers` : n'importe
qui atteignant son URL peut demarrer un L4. Fermer cet acces suppose que les
appelants -- le web et les 9 jobs Cloud Run -- portent un jeton d'identite
signe par Google, en plus du `X-API-Key` applicatif qui, lui, reste.

Le piege que ces tests couvrent : `health_check` n'est PAS un `_post`, c'est un
`httpx.get` direct sans en-tetes. Sans lui, le basculement IAM le ferait passer
en 403, donc en « degraded », et l'adaptateur de repli cesserait de router vers
le brain -- une panne fonctionnelle sans aucune erreur visible.
"""

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from adapters.inference import brain_api_adapter as mod
from adapters.inference.brain_api_adapter import BrainAPIAdapter

REQUEST = "adapters.inference.brain_api_adapter.safe_http_request"
TOKEN = "adapters.inference.brain_api_adapter._identity_token"


def _resp(payload, status=200):
    r = MagicMock()
    r.status_code = status
    r.json.return_value = payload
    return r


@pytest.fixture(autouse=True)
def _sur_cloud_run(monkeypatch):
    """Purge le cache -- etat de module, sinon l'ordre des tests deciderait de
    leur resultat -- et place par defaut le cas « on tourne sur Cloud Run ».

    Sans `K_SERVICE`, l'adaptateur renonce au jeton avant meme de regarder le
    cache : c'est voulu, mais ca rendrait muets tous les tests de cache. Le
    test du cas contraire retire la variable explicitement."""
    monkeypatch.setenv("K_SERVICE", "animetix-web")
    mod._TOKEN_CACHE.clear()
    yield
    mod._TOKEN_CACHE.clear()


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


def test_identity_token_is_fetched_once_per_audience():
    with patch.object(mod, "_fetch_id_token", return_value="t") as fetch:
        mod._identity_token("https://a.example")
        mod._identity_token("https://a.example")
        mod._identity_token("https://b.example")
    assert fetch.call_count == 2, "le cache doit servir la seconde fois"


def test_identity_token_returns_none_when_fetching_fails():
    """Un serveur de metadonnees indisponible ne doit pas faire tomber la
    generation : on omet l'en-tete et Cloud Run tranche."""
    with patch.object(
        mod, "_fetch_id_token", side_effect=RuntimeError("pas de metadata")
    ):
        assert mod._identity_token("https://a.example") is None


def test_a_failed_fetch_is_cached_briefly():
    """Sans cache negatif, CHAQUE appel repaie le delai d'attente du serveur de
    metadonnees. Mesure sur cette suite : 84 s au depart, plus de 600 s une
    fois le jeton branche sans ce cache. C'est le test qui l'a trouve."""
    with patch.object(
        mod, "_fetch_id_token", side_effect=RuntimeError("boom")
    ) as fetch:
        assert mod._identity_token("https://a.example") is None
        assert mod._identity_token("https://a.example") is None
    assert fetch.call_count == 1, "le second appel doit lire le cache negatif"


def test_a_failed_fetch_expires_quickly(monkeypatch):
    """Le cache negatif reste court : un hoquet passager ne doit pas condamner
    l'audience pour la duree de vie d'un jeton."""
    horloge = {"t": 1000.0}
    monkeypatch.setattr(mod, "time", SimpleNamespace(time=lambda: horloge["t"]))

    with patch.object(mod, "_fetch_id_token", side_effect=RuntimeError("boom")):
        assert mod._identity_token("https://a.example") is None

    horloge["t"] += mod._NEGATIVE_TTL_SECONDS + 1
    with patch.object(mod, "_fetch_id_token", return_value="t") as fetch:
        assert mod._identity_token("https://a.example") == "t"
    assert fetch.call_count == 1


def test_no_token_is_attempted_outside_cloud_run(monkeypatch):
    """Hors Cloud Run il n'existe pas de serveur de metadonnees, et chaque
    tentative paie un delai d'attente. Meme avec le cache negatif, la suite du
    brain passait de 84 s a 164 s. `K_SERVICE` (services) et `CLOUD_RUN_JOB`
    (jobs) sont poses par Cloud Run lui-meme : leur absence est un signal
    fiable et gratuit."""
    monkeypatch.delenv("K_SERVICE", raising=False)
    monkeypatch.delenv("CLOUD_RUN_JOB", raising=False)
    with patch.object(mod, "_fetch_id_token") as fetch:
        assert mod._identity_token("https://a.example") is None
    fetch.assert_not_called()


def test_token_is_attempted_on_a_cloud_run_job(monkeypatch):
    """Les 9 jobs appellent le brain autant que le service web : les oublier
    aurait casse la generation nocturne apres le basculement IAM."""
    monkeypatch.delenv("K_SERVICE", raising=False)
    monkeypatch.setenv("CLOUD_RUN_JOB", "animetix-sync-catalog")
    with patch.object(mod, "_fetch_id_token", return_value="t") as fetch:
        assert mod._identity_token("https://a.example") == "t"
    fetch.assert_called_once()


def test_token_is_attempted_on_a_cloud_run_service(monkeypatch):
    monkeypatch.setenv("K_SERVICE", "animetix-web")
    with patch.object(mod, "_fetch_id_token", return_value="t") as fetch:
        assert mod._identity_token("https://a.example") == "t"
    fetch.assert_called_once()
