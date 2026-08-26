"""Real-behavior tests for adapters.inference.brain_service.

NOTE: this module is the FastAPI *server* (the "Brain API"), NOT the HTTP
client `brain_api_adapter`. It defines a `FastAPI` app whose endpoints delegate
to a module-level `brain_engine` (a UnifiedInferenceAdapter). At import time it
reads BRAIN_API_KEY and calls sys.exit(1) if missing / equal to the insecure
dev key, so BRAIN_API_KEY must be set to a *non-dev* value before import.

Strategy: drive the app through FastAPI's TestClient. Authentication is bypassed
per-test via app.dependency_overrides[verify_api_key]; every endpoint delegates
to brain_engine, which we monkeypatch to return deterministic values. We assert
the REAL parsed JSON the endpoint builds (base64 round-trips, key names, nesting)
and the REAL 500 error branch (every handler wraps the call in try/except ->
HTTPException(500)). No network, no real inference.
"""

import base64
import os

import pytest
from fastapi.testclient import TestClient

# The module exits at import if BRAIN_API_KEY is missing or the insecure dev key.
# setdefault avoids clobbering a real key from the environment / CI secrets.
os.environ.setdefault("BRAIN_API_KEY", "secure-test-key-brain-api")

# SERVES_TEXT is read once, as a module-level global, at import time (only
# Dockerfile.llm sets it in prod -- correction 1, 2026-08-26). This suite
# exercises /generate and /moderate as the LLM image would see them, so it
# must be "1" before the import below; individual tests that want the brain
# image's 503 branch monkeypatch the module attribute instead of re-importing
# (a reload would silently break every OTHER test file that already captured
# `app`/`brain_engine` at collection -- see test_brain_service_api_key_source.py).
os.environ.setdefault("SERVES_TEXT", "1")

import adapters.inference.brain_service as brain_service_module  # noqa: E402
from adapters.inference.brain_service import (  # noqa: E402
    EXPECTED_API_KEY,
    app,
    brain_engine,
    verify_api_key,
)

VALID_KEY = os.environ["BRAIN_API_KEY"]


@pytest.fixture
def client():
    """TestClient with auth dependency overridden (so handlers actually run)."""
    app.dependency_overrides[verify_api_key] = lambda: VALID_KEY
    c = TestClient(app)
    yield c
    app.dependency_overrides.clear()


@pytest.fixture
def raw_client():
    """TestClient WITHOUT the auth override, to exercise the real auth path."""
    app.dependency_overrides.clear()
    return TestClient(app)


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode("utf-8")


# --- import-time invariant ---------------------------------------------------


def test_expected_api_key_loaded_from_env():
    # Module captured the env var at import; if it had been missing the module
    # would have called sys.exit(1) and import would have failed.
    assert EXPECTED_API_KEY == VALID_KEY


# --- health (no auth) --------------------------------------------------------


def test_health_reports_the_vision_role_without_lying(monkeypatch):
    monkeypatch.setattr(brain_service_module, "SERVES_TEXT", False)
    resp = TestClient(app).get("/health")
    assert resp.status_code == 200
    body = resp.json()
    # `BrainAPIAdapter.health_check` reads `status` from this body as
    # `remote_status` and demotes the adapter out of rotation on anything
    # other than "online" -- this contract must never break.
    assert body["status"] == "online"
    assert body["role"] == "vision"


def test_health_no_longer_probes_a_model_server_on_the_brain_image(monkeypatch):
    """Le brain n'embarque plus Ollama depuis le 2026-08-26 : si /health
    sondait encore `brain_engine.health_check()` (qui dial /api/tags), il
    répondrait "offline" à perpétuité une fois le serveur de modèles retiré,
    et le routeur écarterait tout le brain -- vision comprise."""

    def boom():
        raise AssertionError(
            "/health must not probe a model server -- none exists on this image"
        )

    monkeypatch.setattr(brain_service_module, "SERVES_TEXT", False)
    monkeypatch.setattr(brain_engine, "health_check", boom)
    resp = TestClient(app).get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "online"


def test_health_on_the_brain_image_advertises_no_model_list(monkeypatch):
    """`.models` est le contrat que lit le garde de déploiement du brain. Sur
    l'image vision il n'y a AUCUN serveur de modèles : annoncer une liste,
    fût-elle vide, serait un mensonge de plus dans un fichier qui en a déjà
    payé deux."""
    monkeypatch.setattr(brain_service_module, "SERVES_TEXT", False)
    assert "models" not in TestClient(app).get("/health").json()


# --- health on the LLM image: the payload must be the ENGINE's verdict -------


def test_health_on_the_llm_image_reports_the_engine_verdict(monkeypatch):
    """`brain_service` est le MÊME module sur les deux images. Sur animetix-llm
    (SERVES_TEXT=1) il sert Ollama : rendre la charge utile de rôle vision en
    dur y mettrait hors circuit `_downgrade_if_model_unserved` -- le mécanisme
    même qui a rattrapé la panne `qwen3.5:9b` (tag non baké, 404 sur chaque
    génération, /health « online » pendant six semaines)."""
    monkeypatch.setattr(brain_service_module, "SERVES_TEXT", True)
    monkeypatch.setattr(
        brain_engine,
        "health_check",
        lambda: {"status": "online", "models": [{"name": "qwen3.8:27b"}]},
    )
    body = TestClient(app).get("/health").json()
    assert body["status"] == "online"
    assert [m["name"] for m in body["models"]] == ["qwen3.8:27b"]


def test_health_on_the_llm_image_propagates_a_degraded_engine(monkeypatch):
    """La démotion se joue ici : `BrainAPIAdapter.health_check` lit `status` et
    sort l'adaptateur de la rotation sur toute valeur autre qu'« online ». Si
    /health répondait « online » en dur, un moteur qui 404 resterait dans la
    rotation."""
    monkeypatch.setattr(brain_service_module, "SERVES_TEXT", True)
    monkeypatch.setattr(
        brain_engine,
        "health_check",
        lambda: {"status": "degraded", "models": []},
    )
    assert TestClient(app).get("/health").json()["status"] == "degraded"


# --- authentication (generate) ------------------------------------------------
#
# Correction 1 (2026-08-26): /generate and /moderate were restored to this
# shared module -- deleting them would have shipped animetix-llm, the ONLY
# consumer of these two routes, with no way to generate text. What separates
# the two images is SERVES_TEXT (Dockerfile.llm sets it, Dockerfile.brain does
# not), tested below and in tests/deploy/test_brain_image_serves_a_model.py.


def test_generate_requires_api_key(raw_client):
    # No X-API-Key header -> verify_api_key raises 401.
    resp = raw_client.post("/generate", json={"prompt": "hi"})
    assert resp.status_code == 401
    assert resp.json()["detail"] == "Invalid or missing API Key"


def test_generate_wrong_api_key_rejected(raw_client):
    resp = raw_client.post(
        "/generate", json={"prompt": "hi"}, headers={"X-API-Key": "nope"}
    )
    assert resp.status_code == 401


def test_generate_correct_api_key_accepted(raw_client, monkeypatch):
    class _Res:
        text = "ok"
        metadata = None

    monkeypatch.setattr(brain_engine, "generate", lambda *a, **k: _Res())
    resp = raw_client.post(
        "/generate", json={"prompt": "hi"}, headers={"X-API-Key": VALID_KEY}
    )
    assert resp.status_code == 200


# --- SERVES_TEXT: the brain image never sets it, animetix-llm always does ----


def test_generate_503s_when_this_image_does_not_serve_text(client, monkeypatch):
    """Simulates the brain image (no SERVES_TEXT=1): a 503 that names
    animetix-llm is honest. A missing route or a 500 would lie about why the
    call failed -- this repo has already paid for that twice (a /health that
    said "online" over a dead engine, a model tag that 404ed in silence)."""
    monkeypatch.setattr(brain_service_module, "SERVES_TEXT", False)
    resp = client.post("/generate", json={"prompt": "hi"})
    assert resp.status_code == 503
    assert "animetix-llm" in resp.json()["detail"]


def test_moderate_503s_when_this_image_does_not_serve_text(client, monkeypatch):
    monkeypatch.setattr(brain_service_module, "SERVES_TEXT", False)
    resp = client.post("/moderate", json={"text": "t", "categories": ["x"]})
    assert resp.status_code == 503
    assert "animetix-llm" in resp.json()["detail"]


# --- generate: response shaping ----------------------------------------------


def test_generate_serializes_text_usage_and_logprobs(client, monkeypatch):
    class _LP:
        token = "Na"
        logprob = -0.5
        top_logprobs = [{"Na": -0.5}]

    class _Meta:
        usage = {"prompt_tokens": 3, "completion_tokens": 5}
        logprobs = [_LP()]

    class _Res:
        text = "Naruto"
        metadata = _Meta()

    captured = {}

    def fake_generate(prompt, system_prompt, **kwargs):
        captured["prompt"] = prompt
        captured["system_prompt"] = system_prompt
        captured["kwargs"] = kwargs
        return _Res()

    monkeypatch.setattr(brain_engine, "generate", fake_generate)
    resp = client.post(
        "/generate",
        json={
            "prompt": "Who is the MC?",
            "system_prompt": "SYS",
            "thinking_budget": 32,
            "thinking_mode": True,
            "include_logprobs": True,
        },
        headers={"X-API-Key": VALID_KEY},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["text"] == "Naruto"
    assert body["usage"] == {"prompt_tokens": 3, "completion_tokens": 5}
    assert body["logprobs"] == [
        {"token": "Na", "logprob": -0.5, "top_logprobs": [{"Na": -0.5}]}
    ]
    # The engine received the request fields it should.
    assert captured["prompt"] == "Who is the MC?"
    assert captured["system_prompt"] == "SYS"
    assert captured["kwargs"]["thinking_budget"] == 32
    assert captured["kwargs"]["thinking_mode"] is True
    assert captured["kwargs"]["include_logprobs"] is True


def test_generate_without_metadata_yields_empty_usage_null_logprobs(
    client, monkeypatch
):
    class _Res:
        text = "bare"
        metadata = None

    monkeypatch.setattr(brain_engine, "generate", lambda *a, **k: _Res())
    resp = client.post("/generate", json={"prompt": "x"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["usage"] == {}
    assert body["logprobs"] is None


def test_generate_error_branch_returns_500(client, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("engine down")

    monkeypatch.setattr(brain_engine, "generate", boom)
    resp = client.post("/generate", json={"prompt": "x"})
    assert resp.status_code == 500
    assert resp.json()["detail"] == "Internal server error"


# --- similarity --------------------------------------------------------------


def test_visual_similarity_returns_score(client, monkeypatch):
    captured = {}

    def fake(query, item_id, media_type):
        captured.update(query=query, item_id=item_id, media_type=media_type)
        return 0.87

    monkeypatch.setattr(brain_engine, "calculate_visual_similarity", fake)
    resp = client.post(
        "/similarity/visual",
        json={"query": "naruto vibe", "item_id": "a1", "media_type": "anime"},
    )
    assert resp.status_code == 200
    assert resp.json() == {"score": 0.87}
    assert captured == {
        "query": "naruto vibe",
        "item_id": "a1",
        "media_type": "anime",
    }


def test_visual_similarity_error_branch(client, monkeypatch):
    monkeypatch.setattr(
        brain_engine,
        "calculate_visual_similarity",
        lambda *a, **k: (_ for _ in ()).throw(ValueError("bad")),
    )
    resp = client.post(
        "/similarity/visual",
        json={"query": "q", "item_id": "i", "media_type": "m"},
    )
    assert resp.status_code == 500
    assert resp.json()["detail"] == "Internal server error"


# --- vision: embedding / detect / describe -----------------------------------


def test_vision_embedding_decodes_base64_and_returns_embedding(client, monkeypatch):
    raw = b"\x89PNG-bytes"
    seen = {}

    def fake(img_bytes, model_id):
        seen["img"] = img_bytes
        seen["model_id"] = model_id
        return [0.1, 0.2]

    monkeypatch.setattr(brain_engine, "get_image_embedding", fake)
    resp = client.post(
        "/vision/embedding", json={"image": _b64(raw), "model_id": "clip"}
    )
    assert resp.status_code == 200
    assert resp.json() == {"embedding": [0.1, 0.2]}
    # The endpoint base64-decoded the image before delegating.
    assert seen["img"] == raw
    assert seen["model_id"] == "clip"


def test_vision_embedding_error_branch(client, monkeypatch):
    monkeypatch.setattr(
        brain_engine,
        "get_image_embedding",
        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("emb fail")),
    )
    resp = client.post("/vision/embedding", json={"image": _b64(b"x")})
    assert resp.status_code == 500
    assert resp.json()["detail"] == "Internal server error"


# --- vision: CLIP text-tower embedding (visual search, text query) -----------
#
# The text tower of the SAME CLIP model that encoded the covers -- never the
# generic sentence-transformers encoder (see clip_vision.get_text_embedding_clip).
# Unlike the image embedding route, model_id is REQUIRED here: there is no
# sensible default text tower to fall back to.


def test_vision_embedding_text_reaches_the_encoder_with_the_requested_model_id(
    client, monkeypatch
):
    seen = {}

    def fake(text, model_id):
        seen.update(text=text, model_id=model_id)
        return [0.1, 0.2, 0.3]

    monkeypatch.setattr(brain_engine, "get_text_embedding_clip", fake)
    resp = client.post(
        "/vision/embedding/text",
        json={
            "text": "une fille aux cheveux blancs",
            "model_id": "dudcjs2779/anime-style-tag-clip",
        },
    )
    assert resp.status_code == 200
    assert resp.json() == {"embedding": [0.1, 0.2, 0.3]}
    assert seen == {
        "text": "une fille aux cheveux blancs",
        "model_id": "dudcjs2779/anime-style-tag-clip",
    }


def test_vision_embedding_text_error_branch_is_honest_never_a_200(client, monkeypatch):
    monkeypatch.setattr(
        brain_engine,
        "get_text_embedding_clip",
        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("clip text fail")),
    )
    resp = client.post("/vision/embedding/text", json={"text": "x", "model_id": "m"})
    assert resp.status_code == 500
    assert resp.json()["detail"] == "Internal server error"


def test_vision_embedding_text_requires_a_model_id(client):
    # No sensible default text tower: omitting model_id is a 422, not a guess.
    resp = client.post("/vision/embedding/text", json={"text": "x"})
    assert resp.status_code == 422


# --- vision: CCIP character embedding (visual search, character target) -----
#
# CCIP answers "is this the SAME character?" -- a different model, a different
# 768-d space than the CLIP `work` target. No model_id: CCIP is a single model.


def test_vision_character_embedding_reaches_the_ccip_encoder(client, monkeypatch):
    raw = b"\x89PNG-character-portrait"
    seen = {}

    def fake(img_bytes):
        seen["img"] = img_bytes
        return [0.4] * 768

    monkeypatch.setattr(brain_engine, "get_character_embedding", fake)
    resp = client.post("/vision/character/embedding", json={"image": _b64(raw)})
    assert resp.status_code == 200
    assert resp.json() == {"embedding": [0.4] * 768}
    assert seen["img"] == raw


def test_vision_character_embedding_error_branch_is_honest_never_a_200(
    client, monkeypatch
):
    monkeypatch.setattr(
        brain_engine,
        "get_character_embedding",
        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("ccip fail")),
    )
    resp = client.post("/vision/character/embedding", json={"image": _b64(b"x")})
    assert resp.status_code == 500
    assert resp.json()["detail"] == "Internal server error"


def test_vision_detect_returns_objects(client, monkeypatch):
    seen = {}

    def fake(img, labels, model_id):
        seen.update(img=img, labels=labels, model_id=model_id)
        return [{"label": "person", "box": [0, 0, 1, 1]}]

    monkeypatch.setattr(brain_engine, "detect_objects", fake)
    resp = client.post(
        "/vision/detect",
        json={"image": _b64(b"img"), "candidate_labels": ["person", "dog"]},
    )
    assert resp.status_code == 200
    assert resp.json() == {"objects": [{"label": "person", "box": [0, 0, 1, 1]}]}
    assert seen["labels"] == ["person", "dog"]
    assert seen["img"] == b"img"


def test_vision_describe_returns_description(client, monkeypatch):
    monkeypatch.setattr(
        brain_engine,
        "generate_image_description",
        lambda img, prompt: f"desc:{prompt}",
    )
    resp = client.post("/vision/describe", json={"image": _b64(b"img"), "prompt": "go"})
    assert resp.status_code == 200
    assert resp.json() == {"description": "desc:go"}


def test_vision_describe_error_branch(client, monkeypatch):
    monkeypatch.setattr(
        brain_engine,
        "generate_image_description",
        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("vlm down")),
    )
    resp = client.post("/vision/describe", json={"image": _b64(b"img")})
    assert resp.status_code == 500


# --- video describe / embeddings / localize ----------------------------------


def test_video_describe(client, monkeypatch):
    monkeypatch.setattr(
        brain_engine, "generate_video_description", lambda vid, prompt: "a fight"
    )
    resp = client.post("/video/describe", json={"video": _b64(b"vid")})
    assert resp.status_code == 200
    assert resp.json() == {"description": "a fight"}


def test_video_embeddings(client, monkeypatch):
    monkeypatch.setattr(
        brain_engine,
        "get_video_temporal_embeddings",
        lambda vid: [{"t": 0, "v": [0.1]}],
    )
    resp = client.post("/video/embeddings", json={"video": _b64(b"vid")})
    assert resp.status_code == 200
    assert resp.json() == {"embeddings": [{"t": 0, "v": [0.1]}]}


def test_video_localize(client, monkeypatch):
    seen = {}

    def fake(vid, queries):
        seen["queries"] = queries
        return [{"start": 1, "end": 2}]

    monkeypatch.setattr(brain_engine, "localize_video_actions", fake)
    resp = client.post(
        "/video/localize", json={"video": _b64(b"vid"), "queries": ["run"]}
    )
    assert resp.status_code == 200
    assert resp.json() == {"actions": [{"start": 1, "end": 2}]}
    assert seen["queries"] == ["run"]


def test_video_localize_error_branch(client, monkeypatch):
    monkeypatch.setattr(
        brain_engine,
        "localize_video_actions",
        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("loc fail")),
    )
    resp = client.post(
        "/video/localize", json={"video": _b64(b"vid"), "queries": ["x"]}
    )
    assert resp.status_code == 500


# --- rerank: documents / vision ----------------------------------------------


def test_rerank_documents(client, monkeypatch):
    seen = {}

    def fake(query, documents):
        seen.update(query=query, documents=documents)
        return [0.9, 0.1]

    monkeypatch.setattr(brain_engine, "rerank_documents", fake)
    resp = client.post("/v1/rerank", json={"query": "q", "documents": ["d1", "d2"]})
    assert resp.status_code == 200
    assert resp.json() == {"scores": [0.9, 0.1]}
    assert seen == {"query": "q", "documents": ["d1", "d2"]}


def test_vision_rerank(client, monkeypatch):
    seen = {}

    def fake(query, urls, system_prompt):
        seen.update(query=query, urls=urls, system_prompt=system_prompt)
        return [{"url": "a", "score": 1.0}]

    monkeypatch.setattr(brain_engine, "visual_rerank", fake)
    resp = client.post(
        "/vision/rerank",
        json={"query": "q", "image_urls": ["a", "b"], "system_prompt": "judge"},
    )
    assert resp.status_code == 200
    assert resp.json() == {"reranked_items": [{"url": "a", "score": 1.0}]}
    assert seen["urls"] == ["a", "b"]
    assert seen["system_prompt"] == "judge"


def test_rerank_documents_error_branch(client, monkeypatch):
    monkeypatch.setattr(
        brain_engine,
        "rerank_documents",
        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("rr fail")),
    )
    resp = client.post("/v1/rerank", json={"query": "q", "documents": ["d"]})
    assert resp.status_code == 500


# --- vision: depth (base64 round-trip) / classify ----------------------------


def test_vision_depth_roundtrips_base64(client, monkeypatch):
    depth_bytes = b"\x00\x01depthmap"
    monkeypatch.setattr(brain_engine, "estimate_depth", lambda img: depth_bytes)
    resp = client.post("/vision/depth", json={"image": _b64(b"img")})
    assert resp.status_code == 200
    # Endpoint re-encodes the depth bytes to base64.
    assert resp.json() == {"depth_b64": _b64(depth_bytes)}
    assert base64.b64decode(resp.json()["depth_b64"]) == depth_bytes


def test_vision_classify(client, monkeypatch):
    seen = {}

    def fake(img, labels, model_id):
        seen.update(labels=labels, model_id=model_id)
        return {"cat": 0.8, "dog": 0.2}

    monkeypatch.setattr(brain_engine, "classify_image", fake)
    resp = client.post(
        "/vision/classify",
        json={"image": _b64(b"img"), "candidate_labels": ["cat", "dog"]},
    )
    assert resp.status_code == 200
    assert resp.json() == {"labels": {"cat": 0.8, "dog": 0.2}}
    assert seen["labels"] == ["cat", "dog"]


def test_vision_classify_error_branch(client, monkeypatch):
    monkeypatch.setattr(
        brain_engine,
        "classify_image",
        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("cls fail")),
    )
    resp = client.post(
        "/vision/classify",
        json={"image": _b64(b"img"), "candidate_labels": ["x"]},
    )
    assert resp.status_code == 500


# --- transforms: image / video anime -----------------------------------------


def test_transform_image_anime(client, monkeypatch):
    seen = {}

    def fake(img, style, prompt):
        seen.update(style=style, prompt=prompt)
        return "anime.png"

    monkeypatch.setattr(brain_engine, "transform_image_to_anime", fake)
    resp = client.post(
        "/vision/transform/anime",
        json={"image": _b64(b"img"), "studio_style": "ghibli", "prompt": "p"},
    )
    assert resp.status_code == 200
    assert resp.json() == {"image_url_or_b64": "anime.png"}
    assert seen == {"style": "ghibli", "prompt": "p"}


def test_transform_video_anime(client, monkeypatch):
    monkeypatch.setattr(
        brain_engine,
        "transform_video_to_anime",
        lambda vid, style, prompt: "anime.mp4",
    )
    resp = client.post(
        "/video/transform/anime",
        json={"video": _b64(b"vid"), "studio_style": "madhouse"},
    )
    assert resp.status_code == 200
    assert resp.json() == {"video_url_or_b64": "anime.mp4"}


def test_transform_image_anime_error_branch(client, monkeypatch):
    monkeypatch.setattr(
        brain_engine,
        "transform_image_to_anime",
        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("tf fail")),
    )
    resp = client.post(
        "/vision/transform/anime",
        json={"image": _b64(b"img"), "studio_style": "s"},
    )
    assert resp.status_code == 500


# --- audio: soundscape / clone / s2s -----------------------------------------


def test_generate_soundscape(client, monkeypatch):
    seen = {}

    def fake(metadata, prompt):
        seen.update(metadata=metadata, prompt=prompt)
        return "snd.wav"

    monkeypatch.setattr(brain_engine, "generate_soundscape", fake)
    resp = client.post(
        "/audio/generate/soundscape",
        json={"video_metadata": {"scene": "battle"}, "prompt": "epic"},
    )
    assert resp.status_code == 200
    assert resp.json() == {"audio_url_or_b64": "snd.wav"}
    assert seen["metadata"] == {"scene": "battle"}
    assert seen["prompt"] == "epic"


def test_clone_voice_roundtrips_base64(client, monkeypatch):
    out_audio = b"\x00\x01synth"
    seen = {}

    def fake(text, ref_bytes, language):
        seen.update(text=text, ref=ref_bytes, language=language)
        return out_audio

    monkeypatch.setattr(brain_engine, "clone_voice", fake)
    resp = client.post(
        "/audio/clone-voice",
        json={
            "text": "bonjour",
            "reference_audio": _b64(b"ref-audio"),
            "language": "en",
        },
    )
    assert resp.status_code == 200
    assert resp.json() == {"audio_b64": _b64(out_audio)}
    # Reference audio was base64-decoded before delegating.
    assert seen["ref"] == b"ref-audio"
    assert seen["language"] == "en"


def test_speech_to_speech_roundtrips_base64(client, monkeypatch):
    out_audio = b"reply-audio"
    monkeypatch.setattr(
        brain_engine, "speech_to_speech", lambda aud, system_prompt: out_audio
    )
    resp = client.post(
        "/audio/speech-to-speech",
        json={"audio": _b64(b"in-audio"), "system_prompt": "be nice"},
    )
    assert resp.status_code == 200
    assert resp.json() == {"audio_b64": _b64(out_audio)}


def test_clone_voice_error_branch(client, monkeypatch):
    monkeypatch.setattr(
        brain_engine,
        "clone_voice",
        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("voice fail")),
    )
    resp = client.post(
        "/audio/clone-voice",
        json={"text": "t", "reference_audio": _b64(b"ref")},
    )
    assert resp.status_code == 500


# --- manga: process / translate / inpaint ------------------------------------


def test_process_manga_page_returns_full_json(client, monkeypatch):
    monkeypatch.setattr(
        brain_engine,
        "process_manga_page",
        lambda img: {"panels": [{"id": 1}], "text": "x"},
    )
    resp = client.post("/vision/manga/process", json={"image": _b64(b"img")})
    assert resp.status_code == 200
    # Endpoint returns the engine result verbatim (no wrapping key).
    assert resp.json() == {"panels": [{"id": 1}], "text": "x"}


def test_translate_manga_page(client, monkeypatch):
    seen = {}

    def fake(img, target_lang):
        seen["target_lang"] = target_lang
        return {"translated": True}

    monkeypatch.setattr(brain_engine, "translate_manga_page", fake)
    resp = client.post(
        "/vision/manga/translate",
        json={"image": _b64(b"img"), "target_lang": "English"},
    )
    assert resp.status_code == 200
    assert resp.json() == {"translated": True}
    assert seen["target_lang"] == "English"


def test_inpaint_manga_page(client, monkeypatch):
    placements = [{"x": 1, "y": 2, "text": "hi"}]
    seen = {}

    def fake(img, text_placements):
        seen["placements"] = text_placements
        return "out.png"

    monkeypatch.setattr(brain_engine, "inpaint_text_bubbles", fake)
    resp = client.post(
        "/vision/manga/inpaint",
        json={"image": _b64(b"img"), "text_placements": placements},
    )
    assert resp.status_code == 200
    assert resp.json() == {"image_url_or_b64": "out.png"}
    assert seen["placements"] == placements


def test_process_manga_page_error_branch(client, monkeypatch):
    monkeypatch.setattr(
        brain_engine,
        "process_manga_page",
        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("manga fail")),
    )
    resp = client.post("/vision/manga/process", json={"image": _b64(b"img")})
    assert resp.status_code == 500


# --- diagnostics / uncertainty -----------------------------------------------


def test_diagnostics(client, monkeypatch):
    seen = {}

    def fake(prompt, completion):
        seen.update(prompt=prompt, completion=completion)
        return {"attn": [[1.0]]}

    monkeypatch.setattr(brain_engine, "get_diagnostics", fake)
    resp = client.post("/diagnostics", json={"prompt": "p", "completion": "c"})
    assert resp.status_code == 200
    assert resp.json() == {"diagnostics": {"attn": [[1.0]]}}
    assert seen == {"prompt": "p", "completion": "c"}


def test_uncertainty(client, monkeypatch):
    monkeypatch.setattr(
        brain_engine,
        "calculate_uncertainty",
        lambda prompt, completion: {"entropy": 0.4, "perplexity": 1.2},
    )
    resp = client.post("/uncertainty", json={"prompt": "p", "completion": "c"})
    assert resp.status_code == 200
    assert resp.json() == {"uncertainty_metrics": {"entropy": 0.4, "perplexity": 1.2}}


def test_uncertainty_error_branch(client, monkeypatch):
    monkeypatch.setattr(
        brain_engine,
        "calculate_uncertainty",
        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("unc fail")),
    )
    resp = client.post("/uncertainty", json={"prompt": "p", "completion": "c"})
    assert resp.status_code == 500


# --- 3d / moderation / late-interaction / generate ---------------------------


def test_generate_3d_decodes_both_base64(client, monkeypatch):
    seen = {}

    def fake(img_bytes, depth_bytes):
        seen.update(img=img_bytes, depth=depth_bytes)
        return {"points": 1000}

    monkeypatch.setattr(brain_engine, "generate_3d_scene", fake)
    resp = client.post(
        "/vision/generate-3d",
        json={"image": _b64(b"img"), "depth_map": _b64(b"depth")},
    )
    assert resp.status_code == 200
    assert resp.json() == {"scene_data": {"points": 1000}}
    # Both inputs were base64-decoded before delegating.
    assert seen["img"] == b"img"
    assert seen["depth"] == b"depth"


def test_moderate(client, monkeypatch):
    seen = {}

    def fake(text, categories):
        seen.update(text=text, categories=categories)
        return {"is_safe": False, "detected_categories": ["nsfw"]}

    monkeypatch.setattr(brain_engine, "moderate_content", fake)
    resp = client.post("/moderate", json={"text": "bad", "categories": ["nsfw"]})
    assert resp.status_code == 200
    assert resp.json() == {
        "moderation": {"is_safe": False, "detected_categories": ["nsfw"]}
    }
    assert seen == {"text": "bad", "categories": ["nsfw"]}


def test_vision_late_interaction(client, monkeypatch):
    monkeypatch.setattr(
        brain_engine,
        "get_multimodal_late_interaction",
        lambda img: [[0.1, 0.2], [0.3, 0.4]],
    )
    resp = client.post("/vision/late-interaction", json={"image": _b64(b"img")})
    assert resp.status_code == 200
    assert resp.json() == {"embeddings": [[0.1, 0.2], [0.3, 0.4]]}


def test_vision_generate_image(client, monkeypatch):
    seen = {}

    def fake(prompt, style):
        seen.update(prompt=prompt, style=style)
        return "http://img/1.png"

    monkeypatch.setattr(brain_engine, "generate_image", fake)
    resp = client.post("/vision/generate", json={"prompt": "a cat", "style": "ghibli"})
    assert resp.status_code == 200
    assert resp.json() == {"image_url_or_b64": "http://img/1.png"}
    assert seen == {"prompt": "a cat", "style": "ghibli"}


def test_generate_3d_error_branch(client, monkeypatch):
    monkeypatch.setattr(
        brain_engine,
        "generate_3d_scene",
        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("3d fail")),
    )
    resp = client.post(
        "/vision/generate-3d",
        json={"image": _b64(b"img"), "depth_map": _b64(b"depth")},
    )
    assert resp.status_code == 500


def test_moderate_error_branch(client, monkeypatch):
    monkeypatch.setattr(
        brain_engine,
        "moderate_content",
        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("mod fail")),
    )
    resp = client.post("/moderate", json={"text": "t", "categories": ["x"]})
    assert resp.status_code == 500


def test_vision_generate_image_error_branch(client, monkeypatch):
    monkeypatch.setattr(
        brain_engine,
        "generate_image",
        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("gen fail")),
    )
    resp = client.post("/vision/generate", json={"prompt": "x"})
    assert resp.status_code == 500
