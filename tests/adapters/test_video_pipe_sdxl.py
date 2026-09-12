"""`transform_video_to_anime` pose un `CrossFrameAttentionProcessor` sur
`pipe.unet` : FLUX (le modele image, `LOCAL_DIFFUSION_MODEL_ID`) n'a pas
d'UNet. La video charge donc son propre pipeline de la famille SD/SDXL
(`LOCAL_VIDEO_DIFFUSION_MODEL`, sd-turbo en local, sdxl-turbo en prod) dans
`_video_pipe`, l'attribut que `MODEL_ATTRS_BY_CAPABILITY["sdxl_turbo"]`
declare deja -- et ne touche plus jamais a `_img2img_pipe`.
"""

import importlib
import sys
from unittest.mock import MagicMock, patch

import numpy as np
import pytest
from adapters.inference import image_gen_mixin
from adapters.inference.unified_inference_adapter import UnifiedInferenceAdapter
from PIL import Image

VIDEO_MODEL = "sentinel/video-diffusion-model"


@pytest.fixture
def engine(monkeypatch):
    monkeypatch.setenv("LLM_API_URL", "http://localhost:11434/v1")
    return UnifiedInferenceAdapter(api_base="http://localhost:11434/v1", model_name="x")


@pytest.fixture(autouse=True)
def _cuda_available(monkeypatch):
    import torch

    monkeypatch.setattr(torch.cuda, "is_available", lambda: True)


@pytest.fixture(autouse=True)
def _two_frames(monkeypatch):
    """Le decodage MP4 n'est pas l'objet du test : deux images noires, 24 fps.

    `import_module` et non `from core.utils import video_frames` : la purge de
    `sys.modules` du conftest laisse l'attribut du paquet pointer sur un module
    mort, alors que l'import local du mixin repasse par `sys.modules`."""
    video_frames = importlib.import_module("core.utils.video_frames")

    frames = [np.zeros((64, 64, 3), dtype=np.uint8)] * 2
    monkeypatch.setattr(
        video_frames, "read_video", lambda data, max_frames=8: (frames, 24.0)
    )
    monkeypatch.setattr(image_gen_mixin, "imageio", MagicMock())


def _fake_diffusers():
    """`diffusers` entier remplace dans `sys.modules` (comme
    `test_video_analysis_use_4bit.py`) : le pipeline rend autant d'images
    qu'il en recoit."""
    fake = MagicMock()

    def _run(*args, **kwargs):
        result = MagicMock()
        result.images = [Image.new("RGB", (64, 64)) for _ in kwargs["image"]]
        return result

    pipe = fake.AutoPipelineForImage2Image.from_pretrained.return_value
    pipe.side_effect = _run
    # Comme un vrai UNet : un processeur d'origine par couche d'attention.
    pipe.unet.attn_processors = {
        "down.attn1.processor": MagicMock(name="base_attn1"),
        "down.attn2.processor": MagicMock(name="base_attn2"),
    }
    return {
        "diffusers": fake,
        "diffusers.models": fake.models,
        "diffusers.models.attention_processor": fake.models.attention_processor,
    }


def test_video_loads_its_own_pipeline_from_the_video_model(monkeypatch, engine):
    monkeypatch.setattr(image_gen_mixin, "LOCAL_VIDEO_DIFFUSION_MODEL", VIDEO_MODEL)
    load_img2img = MagicMock(name="_load_img2img")
    monkeypatch.setattr(engine, "_load_img2img", load_img2img)
    modules = _fake_diffusers()

    with patch.dict(sys.modules, modules):
        result = engine.transform_video_to_anime(b"mp4", "Ufotable")

    assert result.startswith("data:video/mp4;base64,")
    from_pretrained = modules["diffusers"].AutoPipelineForImage2Image.from_pretrained
    from_pretrained.assert_called_once()
    assert from_pretrained.call_args.args[0] == VIDEO_MODEL
    assert engine._video_pipe is from_pretrained.return_value
    assert getattr(engine, "_img2img_pipe", None) is None
    load_img2img.assert_not_called()


def test_video_sets_the_cross_frame_processor_on_the_video_unet(monkeypatch, engine):
    modules = _fake_diffusers()

    with patch.dict(sys.modules, modules):
        engine.transform_video_to_anime(b"mp4", "Ufotable")

    unet = engine._video_pipe.unet
    first, last = (
        unet.set_attn_processor.call_args_list[0],
        unet.set_attn_processor.call_args_list[-1],
    )
    # Un processeur inter-images PAR couche, chacun enveloppant le processeur
    # d'origine de sa couche (jamais lui-meme : c'etait la recursion infinie).
    posed = first.args[0]
    assert set(posed) == set(unet.attn_processors)
    for name, proc in posed.items():
        assert isinstance(proc, image_gen_mixin.CrossFrameAttentionProcessor)
        assert proc.base_processor is unet.attn_processors[name]
    # Les processeurs d'origine sont remis apres la generation, sur le meme UNet
    # -- pas un `AttnProcessor()` neuf, qui degraderait l'UNet en chemin lent.
    assert last.args[0] == unet.attn_processors


def test_video_pipe_is_reused_once_loaded(monkeypatch, engine):
    modules = _fake_diffusers()

    with patch.dict(sys.modules, modules):
        engine.transform_video_to_anime(b"mp4", "Ufotable")
        engine.transform_video_to_anime(b"mp4", "Ufotable")

    modules["diffusers"].AutoPipelineForImage2Image.from_pretrained.assert_called_once()
    # Charge par `_lazy_load` : `release_models` saura le rendre.
    assert "_video_pipe" in engine._lazy_loaded
