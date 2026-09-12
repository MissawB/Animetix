"""Liberer la VRAM entre deux capacites lourdes.

Sur un GPU de 8 Go, XTTS, AudioLDM, Stable Diffusion et un VLM ne cohabitent
pas : la sonde locale doit pouvoir decharger un mixin avant d'en charger un
autre. Les mixins chargent leurs modeles dans des attributs (`_tts_model`,
`pipe`, `_vlm_model`...), parfois via `_lazy_load`, parfois directement.
`release_models()` doit couvrir les deux.
"""

from unittest.mock import MagicMock

from adapters.inference.fallback_adapter import FallbackInferenceAdapter
from adapters.inference.lazy_load_mixin import LazyLoadMixin
from adapters.inference.unified_inference_adapter import UnifiedInferenceAdapter


class _Loader(LazyLoadMixin):
    def __init__(self):
        self._thing = None

    def load(self):
        self._lazy_load("_thing", self._build, label="thing")

    def _build(self):
        self._thing = object()


def test_lazy_load_records_what_it_loaded_and_release_frees_it():
    loader = _Loader()
    loader.load()
    assert loader._thing is not None
    assert "_thing" in loader._lazy_loaded

    freed = loader.release_models()

    assert freed == ["_thing"]
    assert loader._thing is None
    assert loader.release_models() == []  # idempotent


def test_unified_release_covers_attributes_loaded_outside_lazy_load(monkeypatch):
    monkeypatch.setenv("LLM_API_URL", "http://localhost:11434/v1")
    engine = UnifiedInferenceAdapter(
        api_base="http://localhost:11434/v1", model_name="x"
    )
    engine._tts_model = MagicMock()  # charge directement par AudioMixin
    engine._vlm_model = MagicMock()  # charge directement par VlmMixin
    engine.pipe = MagicMock()  # ImageGenMixin
    engine._clip_model = MagicMock()  # charge directement par ClipVisionMixin
    engine._colpali_model = MagicMock()  # charge directement par ClipVisionMixin
    engine._colpali_processor = MagicMock()  # charge directement par ClipVisionMixin
    engine._detector_pipeline = MagicMock()  # charge directement par VlmMixin

    freed = engine.release_models()

    assert set(freed) == {
        "_tts_model",
        "_vlm_model",
        "pipe",
        "_clip_model",
        "_colpali_model",
        "_colpali_processor",
        "_detector_pipeline",
    }
    assert engine._tts_model is None
    assert engine._vlm_model is None
    assert engine.pipe is None
    assert engine._clip_model is None
    assert engine._colpali_model is None
    assert engine._colpali_processor is None
    assert engine._detector_pipeline is None


def test_unified_release_frees_cross_encoder_nested_in_rerank_component(monkeypatch):
    monkeypatch.setenv("LLM_API_URL", "http://localhost:11434/v1")
    engine = UnifiedInferenceAdapter(
        api_base="http://localhost:11434/v1", model_name="x"
    )
    # RerankComponent charge son CrossEncoder via _lazy_load (pas directement) :
    # on simule ce chemin plutot que d'assigner l'attribut a la main, sinon
    # _lazy_loaded ne le suivrait pas et le test mentirait sur le comportement reel.
    engine._rerank._lazy_load(
        "_cross_encoder",
        lambda: setattr(engine._rerank, "_cross_encoder", MagicMock()),
        label="test",
    )

    freed = engine.release_models()

    assert "_rerank._cross_encoder" in freed
    assert engine._rerank._cross_encoder is None


def test_local_text_adapter_releases_its_model_and_reloads_on_demand():
    """La chaine locale texte (LocalText, CompactReasoning) charge `model` et
    `tokenizer` hors de `_lazy_load` : sans surcharge, `release_models()`
    heritait du mixin et ne liberait RIEN — si le groupe B tombait sur eux,
    leurs poids (3B+) restaient en VRAM pendant les labos lourds."""
    from adapters.inference.local_text_adapter import LocalTextAdapter

    adapter = LocalTextAdapter(model_id="fake-id")
    adapter.model, adapter.tokenizer = MagicMock(), MagicMock()
    assert adapter._is_loaded()

    freed = adapter.release_models()

    assert freed == ["model", "tokenizer"]
    assert adapter.model is None and adapter.tokenizer is None
    assert not adapter._is_loaded()  # le prochain appel rechargera
    assert adapter.release_models() == []


def test_fallback_delegates_release_to_every_adapter_that_can():
    a = MagicMock(spec=["release_models"])
    a.release_models.return_value = ["_tts_model"]
    a.__class__.__name__ = "A"
    b = MagicMock(spec=[])  # pas de release_models : ignore, pas d'erreur
    fallback = FallbackInferenceAdapter(adapters=[a, b])

    assert fallback.release_models() == {"A": ["_tts_model"]}
