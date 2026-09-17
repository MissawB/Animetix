"""Un chargement XTTS/AudioLDM echoue devait rendre une erreur d'inference
lisible, pas un `AttributeError` qui avale la vraie cause.

`_lazy_load("_tts_model", self._build_xtts, label="XTTS")` (et l'equivalent
AudioLDM) avalait l'echec par defaut (`on_error="swallow"`), puis le code
utilisait `self._tts_model` -> `AttributeError`. La vraie cause (ex. licence
coqui, « EOF when reading a line ») etait perdue. `_load_stt` fait deja
`on_error="raise"` pour Kyutai STT : meme convention.
"""

import pytest
from adapters.inference.unified_inference_adapter import UnifiedInferenceAdapter
from core.domain.exceptions import InferenceError


@pytest.fixture
def engine(monkeypatch):
    monkeypatch.setenv("LLM_API_URL", "http://localhost:11434/v1")
    return UnifiedInferenceAdapter(api_base="http://localhost:11434/v1", model_name="x")


def test_a_failed_xtts_load_raises_inference_error_with_the_real_cause(
    monkeypatch, engine
):
    monkeypatch.setattr(
        engine,
        "_build_xtts",
        lambda: (_ for _ in ()).throw(EOFError("EOF when reading a line")),
    )
    # torch.cuda.is_available() doit rendre True pour atteindre _lazy_load.
    import torch

    monkeypatch.setattr(torch.cuda, "is_available", lambda: True)

    with pytest.raises(InferenceError) as exc:
        engine.clone_voice("bonjour", b"wav", "fr")

    assert "XTTS" in str(exc.value)
    assert "EOF" in str(exc.value)


def test_a_failed_audioldm_load_raises_inference_error_with_the_real_cause(
    monkeypatch, engine
):
    monkeypatch.setattr(
        engine,
        "_build_audioldm",
        lambda: (_ for _ in ()).throw(EOFError("EOF when reading a line")),
    )
    import torch

    monkeypatch.setattr(torch.cuda, "is_available", lambda: True)

    with pytest.raises(InferenceError) as exc:
        engine.generate_soundscape({"scene": "forest at night", "actions": []})

    assert "AudioLDM" in str(exc.value)
    assert "EOF" in str(exc.value)


def test_a_mounted_xtts_folder_without_config_falls_back_to_the_hub(
    monkeypatch, engine, tmp_path
):
    """Le bucket de prod expose `/mnt/models/xtts_v2/` avec un seul `dummy.txt` :
    `TTS(model_path=dossier)` y tombait en « Unknown config file type »."""
    import sys
    from unittest.mock import MagicMock

    from adapters.inference import audio_mixin

    (tmp_path / "xtts_v2").mkdir()
    (tmp_path / "xtts_v2" / "dummy.txt").write_text("x")
    monkeypatch.setenv("GCP_MODELS_MOUNT_PATH", str(tmp_path))
    fake_tts_api = MagicMock()
    fake_pkg = MagicMock(api=fake_tts_api)
    monkeypatch.setitem(sys.modules, "TTS", fake_pkg)
    monkeypatch.setitem(sys.modules, "TTS.api", fake_tts_api)
    import torch

    monkeypatch.setattr(torch.cuda, "is_available", lambda: False)

    engine._build_xtts()

    fake_tts_api.TTS.assert_called_once_with(audio_mixin.XTTS_MODEL_ID)


def test_a_mounted_xtts_folder_with_config_is_used(monkeypatch, engine, tmp_path):
    import sys
    from unittest.mock import MagicMock

    (tmp_path / "xtts_v2").mkdir()
    (tmp_path / "xtts_v2" / "config.json").write_text("{}")
    monkeypatch.setenv("GCP_MODELS_MOUNT_PATH", str(tmp_path))
    fake_tts_api = MagicMock()
    monkeypatch.setitem(sys.modules, "TTS", MagicMock(api=fake_tts_api))
    monkeypatch.setitem(sys.modules, "TTS.api", fake_tts_api)
    import torch

    monkeypatch.setattr(torch.cuda, "is_available", lambda: False)

    engine._build_xtts()

    fake_tts_api.TTS.assert_called_once_with(model_path=str(tmp_path / "xtts_v2"))
