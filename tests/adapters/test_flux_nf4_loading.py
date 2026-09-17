"""FLUX.1-schnell en bf16 pese ~24 Go sur le L4 a lui seul : a cote du 27B
resident il ne tient qu'en nf4. Quand `DIFFUSION_QUANT == "nf4"`, les trois
constructeurs image (txt2img, img2img, inpainting) passent a `diffusers` un
`PipelineQuantizationConfig` bitsandbytes 4 bits sur `transformer` et
`text_encoder_2`, en bf16 et sans `variant` (les poids fp16 n'ont pas de
sens quantifies). Sans la variable : chargement inchange. Le pipeline video
(SD/SDXL-Turbo, petit et sans `transformer`) n'est jamais quantifie.
"""

import sys
from unittest.mock import MagicMock, patch

import pytest
import torch
from adapters.inference import image_gen_mixin
from adapters.inference.unified_inference_adapter import UnifiedInferenceAdapter


class _FakeQuantConfig:
    """Double de `PipelineQuantizationConfig` qui garde ses arguments."""

    def __init__(
        self, quant_backend=None, quant_kwargs=None, components_to_quantize=None
    ):
        self.quant_backend = quant_backend
        self.quant_kwargs = quant_kwargs
        self.components_to_quantize = components_to_quantize


@pytest.fixture
def engine(monkeypatch):
    monkeypatch.setenv("LLM_API_URL", "http://localhost:11434/v1")
    return UnifiedInferenceAdapter(api_base="http://localhost:11434/v1", model_name="x")


@pytest.fixture(autouse=True)
def _cuda_available(monkeypatch):
    # fp16 + variant "fp16" attendus hors quantification : ce que le L4 fait.
    monkeypatch.setattr(torch.cuda, "is_available", lambda: True)


@pytest.fixture
def fake_diffusers():
    fake = MagicMock()
    fake.PipelineQuantizationConfig = _FakeQuantConfig
    with patch.dict(sys.modules, {"diffusers": fake}):
        yield fake


BUILDERS = [
    ("_build_txt2img", "AutoPipelineForText2Image", "pipe"),
    ("_build_img2img", "AutoPipelineForImage2Image", "_img2img_pipe"),
    ("_build_inpainting", "AutoPipelineForInpainting", "_inpaint_pipe"),
]


@pytest.mark.parametrize("builder, auto_cls, attr", BUILDERS)
def test_nf4_quantizes_transformer_and_text_encoder_2(
    monkeypatch, engine, fake_diffusers, builder, auto_cls, attr
):
    monkeypatch.setattr(image_gen_mixin, "DIFFUSION_QUANT", "nf4")

    getattr(engine, builder)()

    kwargs = getattr(fake_diffusers, auto_cls).from_pretrained.call_args.kwargs
    qc = kwargs["quantization_config"]
    assert isinstance(qc, _FakeQuantConfig)
    assert qc.quant_backend == "bitsandbytes_4bit"
    assert qc.quant_kwargs["load_in_4bit"] is True
    assert qc.quant_kwargs["bnb_4bit_quant_type"] == "nf4"
    assert qc.quant_kwargs["bnb_4bit_compute_dtype"] is torch.bfloat16
    assert qc.components_to_quantize == ["transformer", "text_encoder_2"]
    assert kwargs["torch_dtype"] is torch.bfloat16
    assert "variant" not in kwargs
    # bitsandbytes place lui-meme ses modules 4 bits sur le GPU : pas de
    # `.to("cuda")` sur un pipeline quantifie, l'offload CPU suffit.
    pipe = getattr(engine, attr)
    pipe.to.assert_not_called()
    pipe.enable_model_cpu_offload.assert_called_once()


@pytest.mark.parametrize("builder, auto_cls, attr", BUILDERS)
def test_without_quant_the_loading_is_unchanged(
    monkeypatch, engine, fake_diffusers, builder, auto_cls, attr
):
    monkeypatch.setattr(image_gen_mixin, "DIFFUSION_QUANT", None)

    getattr(engine, builder)()

    kwargs = getattr(fake_diffusers, auto_cls).from_pretrained.call_args.kwargs
    assert "quantization_config" not in kwargs
    assert kwargs["torch_dtype"] is torch.float16
    assert kwargs["variant"] == "fp16"
    getattr(engine, attr).to.assert_called_once_with("cuda")


def test_the_video_pipeline_is_never_quantized(monkeypatch, engine, fake_diffusers):
    monkeypatch.setattr(image_gen_mixin, "DIFFUSION_QUANT", "nf4")

    engine._build_video_pipe()

    kwargs = fake_diffusers.AutoPipelineForImage2Image.from_pretrained.call_args.kwargs
    assert "quantization_config" not in kwargs
    assert kwargs["torch_dtype"] is torch.float16
    assert kwargs["variant"] == "fp16"
    engine._video_pipe.to.assert_called_once_with("cuda")


@pytest.mark.parametrize("builder, auto_cls, attr", BUILDERS)
def test_a_second_flux_pipeline_shares_the_components_of_the_first(
    monkeypatch, engine, fake_diffusers, builder, auto_cls, attr
):
    """Mesuré sur le L4 : un second `from_pretrained` relit 34 Go (~11 min) et
    double la VRAM nf4. `from_pipe` sur le pipeline déjà chargé, rien d'autre."""
    monkeypatch.setattr(image_gen_mixin, "DIFFUSION_QUANT", "nf4")
    others = [a for _, _, a in BUILDERS if a != attr]
    existing = MagicMock(name="already_loaded")
    setattr(engine, others[0], existing)

    getattr(engine, builder)()

    auto = getattr(fake_diffusers, auto_cls)
    auto.from_pipe.assert_called_once_with(existing)
    auto.from_pretrained.assert_not_called()
    assert getattr(engine, attr) is auto.from_pipe.return_value


def test_the_first_flux_pipeline_still_loads_from_pretrained(
    monkeypatch, engine, fake_diffusers
):
    monkeypatch.setattr(image_gen_mixin, "DIFFUSION_QUANT", "nf4")
    engine._build_img2img()
    fake_diffusers.AutoPipelineForImage2Image.from_pretrained.assert_called_once()
    fake_diffusers.AutoPipelineForImage2Image.from_pipe.assert_not_called()
