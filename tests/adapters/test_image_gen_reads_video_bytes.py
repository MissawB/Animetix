"""`transform_video_to_anime` lisait la video avec
`imageio.get_reader(BytesIO(video_data))` : imageio v2 ne sait pas choisir de
backend pour un `BytesIO` (mesure sur la sonde locale : "Could not find a
backend to open <_io.BytesIO>", meme avec `format="ffmpeg"`). Depuis D4
l'echec remonte en `InferenceError` (503 honnete), mais la capacite n'a
jamais fonctionne : c'est un defaut de lecture, pas de modele absent.
"""

from unittest.mock import MagicMock

import pytest
from adapters.inference.unified_inference_adapter import UnifiedInferenceAdapter
from PIL import Image

from scripts.probe.labs_fixtures import tiny_mp4


@pytest.fixture
def engine(monkeypatch):
    monkeypatch.setenv("LLM_API_URL", "http://localhost:11434/v1")
    return UnifiedInferenceAdapter(api_base="http://localhost:11434/v1", model_name="x")


@pytest.fixture(autouse=True)
def _cuda_available(monkeypatch):
    import torch

    monkeypatch.setattr(torch.cuda, "is_available", lambda: True)


def _mp4() -> bytes:
    """`imageio-ffmpeg` est desormais une dependance declaree (requirements*.in) :
    son absence doit faire echouer le test, pas le sauter en silence."""
    data = tiny_mp4()
    assert data is not None, "imageio-ffmpeg manque (voir requirements*.in)"
    return data


def test_transform_video_to_anime_reads_real_video_bytes(monkeypatch, engine):
    video_bytes = _mp4()

    img2img_pipe = MagicMock()

    def _fake_call(*args, **kwargs):
        n = len(kwargs["image"])
        result = MagicMock()
        result.images = [Image.new("RGB", (512, 512)) for _ in range(n)]
        return result

    img2img_pipe.side_effect = _fake_call

    def _build_img2img():
        engine._img2img_pipe = img2img_pipe

    monkeypatch.setattr(engine, "_build_img2img", _build_img2img)

    result = engine.transform_video_to_anime(video_bytes, "Ufotable")

    assert result.startswith("data:video/mp4;base64,")
    (call_kwargs,) = [c.kwargs for c in img2img_pipe.call_args_list]
    assert len(call_kwargs["image"]) == 8
