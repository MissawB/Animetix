"""Le transfert de style avalait son echec et rendait "" -- la vue ne voyait
jamais d'exception, debitait, et rendait 200 `{"video_url": ""}`.

`transform_image_to_anime` et `transform_video_to_anime` doivent lever
`InferenceError`, comme le reste des methodes de ce mixin (`generate_image`,
`clone_voice`, ...).
"""

import pytest
from adapters.inference.unified_inference_adapter import UnifiedInferenceAdapter
from core.domain.exceptions import InferenceError


@pytest.fixture
def engine(monkeypatch):
    monkeypatch.setenv("LLM_API_URL", "http://localhost:11434/v1")
    return UnifiedInferenceAdapter(api_base="http://localhost:11434/v1", model_name="x")


@pytest.fixture(autouse=True)
def _cuda_available(monkeypatch):
    import torch

    monkeypatch.setattr(torch.cuda, "is_available", lambda: True)


def test_transform_image_to_anime_raises_instead_of_returning_empty_string(
    monkeypatch, engine
):
    monkeypatch.setattr(
        engine,
        "_build_img2img",
        lambda: (_ for _ in ()).throw(RuntimeError("pipeline load failed")),
    )

    with pytest.raises(InferenceError):
        engine.transform_image_to_anime(b"png", "Ghibli")


def test_transform_video_to_anime_raises_instead_of_returning_empty_string(
    monkeypatch, engine
):
    monkeypatch.setattr(
        engine,
        "_build_video_pipe",
        lambda: (_ for _ in ()).throw(RuntimeError("pipeline load failed")),
    )

    with pytest.raises(InferenceError):
        engine.transform_video_to_anime(b"mp4", "Ufotable")
