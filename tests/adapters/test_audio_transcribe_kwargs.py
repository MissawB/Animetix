"""`_transcribe` doit passer l'audio en kwarg, pas positionnellement.

`KyutaiSpeechToTextProcessor.__call__` (transformers 4.57.6) a pour signature
`(self, images=None, text=None, videos=None, audio=None, **kwargs)`. Passer
les echantillons positionnellement les fait atterrir dans `images`: ils sont
ignores, `inputs` reste vide, et `generate(**{})` plante sur `input_values=None`
('NoneType' object has no attribute 'shape'). Correctif : `audio=samples`.
"""

from unittest.mock import MagicMock, patch

import numpy as np
import pytest
from adapters.inference.unified_inference_adapter import UnifiedInferenceAdapter


@pytest.fixture
def engine(monkeypatch):
    monkeypatch.setenv("LLM_API_URL", "http://localhost:11434/v1")
    return UnifiedInferenceAdapter(api_base="http://localhost:11434/v1", model_name="x")


def test_transcribe_passes_audio_as_kwarg_not_positional(engine):
    engine._stt_processor = MagicMock()
    engine._stt_model = MagicMock()

    processor_output = MagicMock()
    processor_output.to.return_value = {
        "input_values": MagicMock(),
        "padding_mask": MagicMock(),
    }
    engine._stt_processor.return_value = processor_output
    engine._stt_processor.batch_decode.return_value = ["bonjour"]

    fake_segment = MagicMock()
    fake_segment.set_frame_rate.return_value = fake_segment
    fake_segment.set_channels.return_value = fake_segment
    fake_segment.get_array_of_samples.return_value = [0, 1, -1]
    fake_segment.sample_width = 2

    with patch("pydub.AudioSegment.from_file", return_value=fake_segment):
        engine._transcribe(b"wav")

    call = engine._stt_processor.call_args
    assert call.args == ()
    expected_samples = np.array([0, 1, -1], dtype=np.float32) / float(1 << 15)
    np.testing.assert_allclose(call.kwargs["audio"], expected_samples)
