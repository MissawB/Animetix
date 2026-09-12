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
