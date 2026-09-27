"""`/stream_generate` et `/v1/embeddings` : le web les appelait, le brain ne les
servait pas (404 depuis toujours, mesuré en prod le 2026-09-21)."""

import os
import re
from pathlib import Path

from fastapi.testclient import TestClient

os.environ.setdefault("BRAIN_API_KEY", "test-env-key-12345")
os.environ.setdefault("SERVES_TEXT", "1")

import adapters.inference.brain_service as brain_service  # noqa: E402
from adapters.inference.brain_service import (  # noqa: E402
    app,
    brain_engine,
    verify_api_key,
)
from adapters.inference.gpu_budget import GpuBudgetError  # noqa: E402

KEY = {"X-API-Key": "test-env-key-12345"}
ADAPTERS = Path(__file__).resolve().parents[2] / "backend" / "adapters" / "inference"


class _Chunk:
    def __init__(self, text):
        self.text = text


def _client():
    app.dependency_overrides[verify_api_key] = lambda: "test-env-key-12345"
    return TestClient(app)


def teardown_function():
    app.dependency_overrides.clear()


def test_every_path_the_web_calls_is_served_by_the_brain():
    """Garde contre la classe de défaut entière : un chemin appelé par
    l'adaptateur web qui n'existe pas côté brain."""
    called = set()
    for name in ("brain_api_adapter.py", "brain_api_capabilities.py"):
        src = (ADAPTERS / name).read_text(encoding="utf-8")
        called |= set(re.findall(r'"(/[a-z0-9_/\-]+)"', src))
        called |= set(re.findall(r"api_url\}(/[a-z0-9_/\-]+)", src))
    served = {getattr(r, "path", None) for r in app.routes}
    missing = sorted(p for p in called if p not in served)
    assert "/stream_generate" in called and "/v1/embeddings" in called
    assert missing == []


def test_stream_generate_streams_text_and_closes_the_engine_stream(monkeypatch):
    closed = []

    def fake_stream(*args, **kwargs):
        try:
            for piece in ("Mon", "ster ", "est ", "un chef-d'œuvre."):
                yield _Chunk(piece)
        finally:
            closed.append(True)  # le bail GPU « llm » tombe ici

    monkeypatch.setattr(brain_engine, "stream_generate", fake_stream)
    with _client().stream(
        "POST", "/stream_generate", json={"prompt": "Monster ?"}, headers=KEY
    ) as res:
        assert res.status_code == 200
        assert res.headers["content-type"].startswith("text/plain")
        body = "".join(res.iter_text())
    assert body == "Monster est un chef-d'œuvre."
    assert closed == [True]


def test_stream_generate_refused_lease_is_a_real_503(monkeypatch):
    """L'erreur du premier morceau part AVANT les en-têtes : le client voit un
    503 et bascule sur `/generate`, pas un 200 vide."""

    def refused(*args, **kwargs):
        raise GpuBudgetError("plus de VRAM")
        yield  # pragma: no cover

    monkeypatch.setattr(brain_engine, "stream_generate", refused)
    res = _client().post("/stream_generate", json={"prompt": "x"}, headers=KEY)
    assert res.status_code == 503


def test_stream_generate_requires_the_api_key():
    app.dependency_overrides.clear()
    res = TestClient(app).post("/stream_generate", json={"prompt": "x"})
    assert res.status_code == 401


def test_text_embedding_returns_the_vector(monkeypatch):
    monkeypatch.setattr(brain_service, "_embed_text", lambda text: [0.1, 0.2, 0.3])
    res = _client().post("/v1/embeddings", json={"text": "Evangelion"}, headers=KEY)
    assert res.status_code == 200
    assert res.json()["embedding"] == [0.1, 0.2, 0.3]
    assert res.json()["model"] == brain_service.TEXT_EMBEDDING_MODEL


def test_text_embedding_failure_is_a_500_not_an_empty_vector(monkeypatch):
    def broken(text):
        raise RuntimeError("encodeur absent")

    monkeypatch.setattr(brain_service, "_embed_text", broken)
    res = _client().post("/v1/embeddings", json={"text": "x"}, headers=KEY)
    assert res.status_code == 500


def test_generate_forwards_think_false(monkeypatch):
    """`think` doit être déclaré dans GenerateRequest : Pydantic jette en
    silence un champ inconnu, et la modération garderait sa réflexion."""
    seen = {}

    class _Res:
        text = "ok"
        metadata = None

    def fake_generate(*args, **kwargs):
        seen.update(kwargs)
        return _Res()

    monkeypatch.setattr(brain_engine, "generate", fake_generate)
    res = _client().post(
        "/generate",
        json={"prompt": "x", "json_mode": True, "think": False},
        headers=KEY,
    )
    assert res.status_code == 200
    assert seen["think"] is False
