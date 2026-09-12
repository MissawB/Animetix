"""Le bail VRAM enveloppe chaque appel au GPU du moteur unifié.

Ce fichier ne teste pas le bail lui-même (voir test_gpu_budget.py) : il vérifie
que chaque méthode de capacité exécute son travail GPU **entre** l'entrée et la
sortie de `with self.gpu_budget.lease(<clé>)`. Le `FakeBudget` note l'ordre des
événements dans une liste partagée avec les appels HTTP/modèle factices ; c'est
cet ordre, et rien d'autre, qui fait la preuve.

Partie texte (clé `llm`) : `generate`, `generate_structured`, `stream_generate`.
`calculate_uncertainty` et `get_diagnostics` ne parlent pas à Ollama (ils lisent
`_last_completion` / `_last_logprobs`) : rien à tenir, donc rien à tester ici.
"""

import json
from contextlib import contextmanager
from typing import Any, Callable, Iterator, Sequence
from unittest.mock import MagicMock, patch

import httpx
import pytest
from adapters.inference.unified_inference_adapter import UnifiedInferenceAdapter
from pydantic import BaseModel

MODULE = "adapters.inference.unified_inference_adapter"
REQ = f"{MODULE}.safe_http_request"
SAFE_URL = f"{MODULE}.is_safe_url"
CLIENT = f"{MODULE}.httpx.Client"
SLEEP = f"{MODULE}.time.sleep"


class FakeBudget:
    """Un bail qui ne tient rien mais note tout.

    Même surface que `NoopGpuBudget` (`lease`, `residents`, `journal`) pour que
    le reste du moteur ne voie pas la différence ; `events` est la liste
    partagée avec les appels factices, `calls` la suite des clés demandées.
    """

    def __init__(self, events: list[str]) -> None:
        self.events = events
        self.calls: list[str] = []
        self.journal: list[dict[str, Any]] = []

    def residents(self) -> list[str]:
        return []

    @contextmanager
    def lease(self, capability: str) -> Iterator[None]:
        self.calls.append(capability)
        self.events.append(f"enter:{capability}")
        try:
            yield
        finally:
            self.events.append(f"exit:{capability}")


def _resp(payload: Any, status: int = 200) -> MagicMock:
    r = MagicMock()
    r.status_code = status
    r.json.return_value = payload
    r.raise_for_status.return_value = None
    return r


def recording_request(
    events: list[str], responses: Sequence[Any]
) -> Callable[..., Any]:
    """Un `safe_http_request` factice : note « http » puis rend (ou lève) la
    réponse suivante. Une exception dans `responses` est levée telle quelle."""
    it = iter(responses)

    def _request(*_args: Any, **_kwargs: Any) -> Any:
        events.append("http")
        nxt = next(it)
        if isinstance(nxt, BaseException):
            raise nxt
        return nxt

    return _request


def recording_stream_client(events: list[str], lines: Sequence[str]) -> MagicMock:
    """Un `httpx.Client` factice dont le stream note « http » à l'ouverture,
    puis à chaque ligne SSE lue : la dernière ligne prouve que le bail couvre
    toute l'itération, pas seulement l'ouverture de la connexion."""

    def _iter_lines() -> Iterator[str]:
        for line in lines:
            events.append("http")
            yield line

    res = MagicMock()
    res.status_code = 200
    res.raise_for_status.return_value = None
    res.iter_lines.side_effect = _iter_lines

    stream_cm = MagicMock()
    stream_cm.__enter__.return_value = res
    stream_cm.__exit__.return_value = False

    client = MagicMock()

    def _stream(*_args: Any, **_kwargs: Any) -> MagicMock:
        events.append("http")
        return stream_cm

    client.stream.side_effect = _stream

    client_cm = MagicMock()
    client_cm.__enter__.return_value = client
    client_cm.__exit__.return_value = False
    return client_cm


def assert_leased(events: list[str], capability: str, work: str = "http") -> None:
    """Le bail entre avant le premier travail et sort après le dernier."""
    assert work in events, events
    assert events[0] == f"enter:{capability}", events
    assert events[-1] == f"exit:{capability}", events


@pytest.fixture(autouse=True)
def _no_real_sleep():
    with patch(SLEEP):
        yield


@pytest.fixture
def engine() -> tuple[UnifiedInferenceAdapter, list[str]]:
    # Un modèle qui a sa ligne dans GPU_COSTS_MB : sur un poste avec CUDA, le
    # constructeur bâtit un vrai bail et un modèle sans coût journalise une
    # erreur. Le bail réel est remplacé juste après, avant tout appel.
    e = UnifiedInferenceAdapter(
        api_base="http://llm:8000/v1",
        model_name="qwen2.5:7b-instruct",
        api_key="secret",
    )
    events: list[str] = []
    e.gpu_budget = FakeBudget(events)  # type: ignore[assignment]
    return e, events


# --- generate ----------------------------------------------------------------


def test_generate_runs_its_http_call_under_the_llm_lease(engine):
    e, events = engine
    ok = _resp({"choices": [{"message": {"content": "salut"}}]})
    with patch(REQ, side_effect=recording_request(events, [ok])):
        assert e.generate("x").text == "salut"
    assert events == ["enter:llm", "http", "exit:llm"]


def test_generate_holds_one_lease_across_its_retries(engine):
    """Un seul bail pour toutes les tentatives : relâcher entre deux essais
    laisserait un autre modèle s'intercaler et forcerait un rechargement."""
    e, events = engine
    ok = _resp({"choices": [{"message": {"content": "enfin"}}]})
    with patch(
        REQ,
        side_effect=recording_request(events, [httpx.ConnectError("boom"), ok]),
    ):
        assert e.generate("x").text == "enfin"
    assert events == ["enter:llm", "http", "http", "exit:llm"]


# --- generate_structured -----------------------------------------------------


class _User(BaseModel):
    name: str


def test_generate_structured_native_call_is_leased(engine):
    e, events = engine
    native = _resp({"message": {"content": json.dumps({"name": "Rei"})}})
    with patch(REQ, side_effect=recording_request(events, [native])):
        assert e.generate_structured("x", _User).name == "Rei"
    assert events == ["enter:llm", "http", "exit:llm"]


def test_generate_structured_fallback_stays_under_the_outer_lease(engine):
    """Natif refusé -> repli sur `generate` (bail réentrant) : l'entrée
    externe précède le premier appel et sa sortie suit le dernier."""
    e, events = engine
    refused = _resp({}, status=500)
    ok = _resp({"choices": [{"message": {"content": json.dumps({"name": "Asuka"})}}]})
    with patch(REQ, side_effect=recording_request(events, [refused, ok])):
        assert e.generate_structured("x", _User).name == "Asuka"
    assert_leased(events, "llm")
    assert events.count("http") == 2


# --- stream_generate ---------------------------------------------------------


def test_stream_generate_is_leased_for_the_whole_iteration(engine):
    e, events = engine
    lines = [
        "data: " + json.dumps({"choices": [{"delta": {"content": "Hel"}}]}),
        "data: " + json.dumps({"choices": [{"delta": {"content": "lo"}}]}),
        "data: [DONE]",
    ]
    client_cm = recording_stream_client(events, lines)
    with patch(SAFE_URL, return_value=True), patch(CLIENT, return_value=client_cm):
        chunks = list(e.stream_generate("x"))
    assert [c.text for c in chunks] == ["Hel", "lo"]
    # ouverture + 3 lignes lues, toutes entre l'entrée et la sortie du bail
    assert events == ["enter:llm"] + ["http"] * 4 + ["exit:llm"]


def test_stream_generate_takes_no_lease_before_the_first_pull(engine):
    """Un générateur ne fait rien tant qu'on ne l'itère pas : créer le stream
    ne doit pas prendre le bail (sinon un appelant qui prépare deux flux
    tiendrait le GPU pour rien)."""
    e, events = engine
    client_cm = recording_stream_client(events, ["data: [DONE]"])
    with patch(SAFE_URL, return_value=True), patch(CLIENT, return_value=client_cm):
        gen = e.stream_generate("x")
        assert events == []
        list(gen)
    assert_leased(events, "llm")
