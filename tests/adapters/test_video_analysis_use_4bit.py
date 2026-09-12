"""`VideoAnalysisMixin._load_video_vlm` lisait `self.use_4bit`, un attribut que
seul `LocalTextAdapter` definit -- `UnifiedInferenceAdapter` ne l'a pas.

Mesure : `AttributeError: 'UnifiedInferenceAdapter' object has no attribute
'use_4bit'`, avalee par le `except Exception` du chargeur et relevee en
`InferenceError` -- la description video (soundscape) n'a donc jamais
fonctionne sur le moteur unifie.
"""

import sys
from unittest.mock import MagicMock, patch

from adapters.inference.unified_inference_adapter import UnifiedInferenceAdapter


def _fake_torch():
    t = MagicMock()
    t.float16 = "fp16"
    t.float32 = "fp32"
    t.cuda.is_available.return_value = False
    return t


def test_the_video_vlm_loads_on_the_unified_engine_without_use_4bit(monkeypatch):
    monkeypatch.setenv("LLM_API_URL", "http://localhost:11434/v1")
    engine = UnifiedInferenceAdapter(
        api_base="http://localhost:11434/v1", model_name="x"
    )

    fake_tf = MagicMock()
    with patch.dict(sys.modules, {"transformers": fake_tf, "torch": _fake_torch()}):
        engine._load_video_vlm()

    fake_tf.AutoProcessor.from_pretrained.assert_called_once()
    fake_tf.Qwen2VLForConditionalGeneration.from_pretrained.assert_called_once()
