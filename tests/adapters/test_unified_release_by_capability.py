"""Le moteur rend la VRAM une capacité à la fois, et construit son bail.

`release(capability)` est ce que `GpuBudget` appelle pour évincer un résident :
il ne doit toucher qu'aux attributs de CETTE capacité. `release_models()`
reste « tout libérer » (sonde locale, endpoint admin) et garde son contrat de
liste triée. Le bail lui-même se construit dans `__init__` depuis `torch.cuda`
(capacité réelle) et `GPU_COSTS_MB` ; sans CUDA c'est un no-op strict.
"""

import logging
from unittest.mock import MagicMock

import pytest
from adapters.inference.gpu_budget import (
    GpuBudget,
    GpuLeaseMixin,
    NoopGpuBudget,
    reset_process_budget,
)
from adapters.inference.unified_inference_adapter import UnifiedInferenceAdapter


@pytest.fixture(autouse=True)
def _fresh_process_budget():
    """Le bail est un cache de module : chaque test repart d'un processus vierge."""
    reset_process_budget()
    yield
    reset_process_budget()


CAPABILITY_KEYS = {
    "llm",
    "vlm",
    "video_vlm",
    "flux",
    "sdxl_turbo",
    "xtts",
    "audioldm",
    "stt",
    "ocr",
    "depth",
    "clip",
    "colpali",
    "rerank",
}


def _engine(monkeypatch):
    monkeypatch.setenv("LLM_API_URL", "http://localhost:11434/v1")
    return UnifiedInferenceAdapter(
        api_base="http://localhost:11434/v1", model_name="qwen2.5:7b-instruct"
    )


def test_release_frees_only_the_capability_asked(monkeypatch):
    e = _engine(monkeypatch)
    e._vlm_model, e._tts_model = MagicMock(), MagicMock()
    assert e.release("vlm") == ["_vlm_model"]
    assert e._vlm_model is None and e._tts_model is not None


def test_image_vlm_and_video_vlm_are_two_capabilities(monkeypatch):
    """SmolVLM (image) et le VLM vidéo ne se chargent pas ensemble : évincer
    l'un ne doit pas coûter le rechargement de l'autre."""
    e = _engine(monkeypatch)
    e._vlm_model, e._video_vlm = MagicMock(), MagicMock()
    assert e.release("vlm") == ["_vlm_model"]
    assert e._video_vlm is not None
    e._vlm_model = MagicMock()
    assert e.release("video_vlm") == ["_video_vlm"]
    assert e._vlm_model is not None


def test_the_image_vlm_key_reserves_smolvlm_plus_the_detector(monkeypatch):
    from adapters.inference.vlm_mixin import OWLV2_MODEL_ID, SMOLVLM_MODEL_ID
    from core.utils.local_models import LOCAL_VIDEO_VLM_MODEL, gpu_cost_mb

    costs = _engine(monkeypatch)._capability_costs()
    assert costs["vlm"] == gpu_cost_mb(SMOLVLM_MODEL_ID) + gpu_cost_mb(OWLV2_MODEL_ID)
    assert costs["video_vlm"] == gpu_cost_mb(LOCAL_VIDEO_VLM_MODEL)


def test_release_of_an_unloaded_capability_frees_nothing(monkeypatch):
    e = _engine(monkeypatch)
    assert e.release("flux") == []
    assert e.release("capacite-inconnue") == []


def test_release_ocr_frees_the_nested_pipeline(monkeypatch):
    e = _engine(monkeypatch)
    e._manga_ocr._pipeline = MagicMock()
    assert e.release("ocr") == ["_manga_ocr._pipeline"]
    assert e._manga_ocr._pipeline is None


def test_release_rerank_delegates_to_the_component(monkeypatch):
    e = _engine(monkeypatch)
    e._rerank._lazy_load(
        "_cross_encoder",
        lambda: setattr(e._rerank, "_cross_encoder", MagicMock()),
        label="test",
    )
    assert e.release("rerank") == ["_rerank._cross_encoder"]
    assert e._rerank._cross_encoder is None


def test_model_attrs_is_the_union_of_the_capabilities(monkeypatch):
    e = _engine(monkeypatch)
    union = {a for attrs in e.MODEL_ATTRS_BY_CAPABILITY.values() for a in attrs}
    assert set(e.MODEL_ATTRS) == union
    assert isinstance(e.MODEL_ATTRS, tuple)
    assert "_video_pipe" in e.MODEL_ATTRS_BY_CAPABILITY["sdxl_turbo"]


def test_release_models_still_frees_everything(monkeypatch):
    e = _engine(monkeypatch)
    e._vlm_model, e._tts_model, e._video_pipe = MagicMock(), MagicMock(), MagicMock()
    e._manga_ocr._pipeline = MagicMock()
    assert e.release_models() == sorted(
        ["_manga_ocr._pipeline", "_tts_model", "_video_pipe", "_vlm_model"]
    )
    assert e.release_models() == []  # idempotent


def test_release_models_goes_through_the_generic_mixin_path(monkeypatch):
    """La table des attributs et sa lecture vivent sur `GpuLeaseMixin` (tout
    hôte les partage) : Unified ne garde que ses cas `ocr` et `rerank`.
    `release_models()` doit donc passer par le chemin générique pour chaque
    clé, avec les mêmes attentes qu'avant."""
    e = _engine(monkeypatch)
    seen: list[str] = []
    generic = GpuLeaseMixin._drop_capability

    def _spy(self, capability):
        seen.append(capability)
        return generic(self, capability)

    monkeypatch.setattr(GpuLeaseMixin, "_drop_capability", _spy)
    e._vlm_model, e._video_pipe = MagicMock(), MagicMock()
    e._manga_ocr._pipeline = MagicMock()
    assert e.release_models() == ["_manga_ocr._pipeline", "_video_pipe", "_vlm_model"]
    assert set(seen) >= set(GpuLeaseMixin.MODEL_ATTRS_BY_CAPABILITY)
    # La table n'est plus redéfinie sur Unified : une seule source pour tous.
    assert "MODEL_ATTRS_BY_CAPABILITY" not in vars(UnifiedInferenceAdapter)


def test_unified_registers_itself_in_the_process_budget(monkeypatch):
    """Le bail du processus évince via son registre d'hôtes : Unified doit
    s'y inscrire à la construction, sinon ses modèles sont invisibles."""
    monkeypatch.setattr("torch.cuda.is_available", lambda: True)
    monkeypatch.setattr(
        "torch.cuda.mem_get_info", lambda: (6_000 * 2**20, 8_000 * 2**20)
    )
    e = _engine(monkeypatch)
    e._tts_model = MagicMock()
    assert isinstance(e.gpu_budget, GpuBudget)
    assert e.gpu_budget.engine.release("xtts") == ["UnifiedInferenceAdapter._tts_model"]
    assert e._tts_model is None


def test_without_cuda_the_budget_is_a_noop(monkeypatch):
    monkeypatch.setattr("torch.cuda.is_available", lambda: False)
    assert isinstance(_engine(monkeypatch).gpu_budget, NoopGpuBudget)


def test_with_cuda_the_budget_reads_the_real_capacity(monkeypatch):
    monkeypatch.setattr("torch.cuda.is_available", lambda: True)
    monkeypatch.setattr(
        "torch.cuda.mem_get_info", lambda: (6_000 * 2**20, 8_000 * 2**20)
    )
    budget = _engine(monkeypatch).gpu_budget
    assert isinstance(budget, GpuBudget)
    assert budget.capacity_mb == 8_000
    assert budget.costs["llm"] == 5_000  # qwen2.5:7b-instruct
    assert budget.llm is not None and budget.llm.model_name == "qwen2.5:7b-instruct"
    assert budget._mem_free() == 6_000


def test_a_model_without_a_cost_line_degrades_to_a_noop_loudly(monkeypatch, caplog):
    """Un tag inconnu de la table ne doit ni planter le moteur ni se taire :
    sans bail, le L4 retombe dans l'OOM silencieux d'avant."""
    monkeypatch.setattr("torch.cuda.is_available", lambda: True)
    monkeypatch.setattr(
        "torch.cuda.mem_get_info", lambda: (6_000 * 2**20, 8_000 * 2**20)
    )
    monkeypatch.setenv("LLM_API_URL", "http://localhost:11434/v1")
    # Le logger animetix ne propage pas (settings) : on le rouvre pour caplog.
    monkeypatch.setattr(logging.getLogger("animetix"), "propagate", True)
    with caplog.at_level(logging.ERROR):
        e = UnifiedInferenceAdapter(
            api_base="http://localhost:11434/v1", model_name="tag-sans-cout"
        )
    assert isinstance(e.gpu_budget, NoopGpuBudget)
    assert any(
        "tag-sans-cout" in r.getMessage() and r.levelname == "ERROR"
        for r in caplog.records
    )


def test_capability_costs_cover_every_capability_key(monkeypatch):
    e = _engine(monkeypatch)
    costs = e._capability_costs()
    assert set(costs) >= CAPABILITY_KEYS
    assert all(v > 0 for v in costs.values())
