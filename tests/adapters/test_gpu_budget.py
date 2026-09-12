"""Le bail VRAM : ce que LlmResident sait d'Ollama, puis le bail lui-même."""

from unittest.mock import MagicMock

import pytest
from adapters.inference.gpu_budget import (
    GpuBudget,
    GpuBudgetError,
    LlmResident,
    NoopGpuBudget,
)


def _resp(payload, status=200):
    r = MagicMock()
    r.status_code = status
    r.json.return_value = payload
    r.raise_for_status = MagicMock()
    return r


def test_llm_resident_reads_ollama_ps_for_the_served_model():
    request = MagicMock(
        return_value=_resp(
            {"models": [{"name": "qwen2.5:7b-instruct", "size_vram": 5_000_000_000}]}
        )
    )
    llm = LlmResident(
        "http://localhost:11434/v1", "qwen2.5:7b-instruct", request=request
    )
    assert llm.is_loaded() is True
    assert request.call_args.args[:2] == ("GET", "http://localhost:11434/api/ps")


def test_llm_resident_is_not_loaded_when_ollama_lists_another_model():
    request = MagicMock(return_value=_resp({"models": [{"name": "llama3:latest"}]}))
    assert (
        LlmResident(
            "http://localhost:11434/v1", "qwen2.5:7b-instruct", request=request
        ).is_loaded()
        is False
    )


def test_llm_resident_unloads_with_keep_alive_zero():
    request = MagicMock(return_value=_resp({"done": True}))
    LlmResident(
        "http://localhost:11434/v1", "qwen2.5:7b-instruct", request=request
    ).unload()
    method, url = request.call_args.args[:2]
    assert (method, url) == ("POST", "http://localhost:11434/api/generate")
    assert request.call_args.kwargs["json"] == {
        "model": "qwen2.5:7b-instruct",
        "keep_alive": 0,
    }


def test_llm_resident_knows_its_cost():
    assert (
        LlmResident("http://x/v1", "qwen2.5:7b-instruct", request=MagicMock()).cost_mb
        == 5_000
    )


# --- Le bail lui-même ---------------------------------------------------------

COSTS = {
    "llm": 17_700,
    "vlm": 16_000,
    "flux": 12_000,
    "sdxl_turbo": 7_000,
    "xtts": 2_000,
    "depth": 100,
}


class _Gpu:
    """Faux GPU : la VRAM libre suit ce que le bail charge et évince."""

    def __init__(self, capacity=24_000, llm_loaded=True):
        self.capacity, self.used = capacity, {}
        self.llm = MagicMock()
        self.llm.cost_mb = COSTS["llm"]
        self.llm.is_loaded.side_effect = lambda: self.used.get("llm") is not None
        self.llm.unload.side_effect = lambda: self.used.pop("llm", None)
        if llm_loaded:
            self.used["llm"] = COSTS["llm"]
        self.engine = MagicMock()
        self.engine.release.side_effect = lambda cap: (
            [cap] if self.used.pop(cap, None) else []
        )

    def free(self):
        return self.capacity - sum(self.used.values())

    def budget(self, **kw):
        return GpuBudget(
            self.capacity,
            self.llm,
            self.engine,
            mem_free=self.free,
            costs=COSTS,
            sleep=lambda s: None,
            **kw,
        )

    def load(self, cap):  # ce que fait la capacité une fois le bail obtenu
        self.used[cap] = COSTS[cap]


def test_a_small_model_next_to_the_resident_llm_evicts_nothing():
    gpu = _Gpu()
    b = gpu.budget()
    with b.lease("xtts"):
        gpu.load("xtts")
    gpu.llm.unload.assert_not_called()
    gpu.engine.release.assert_not_called()
    # Le LLM déjà chargé est enregistré à l'entrée (plus ancien), xtts après.
    assert b.residents() == ["llm", "xtts"]


def test_a_big_model_unloads_the_llm_first():
    gpu = _Gpu()
    b = gpu.budget()
    with b.lease("vlm"):
        gpu.load("vlm")
    gpu.llm.unload.assert_called_once()
    assert "llm" not in gpu.used and gpu.used["vlm"] == 16_000


def test_the_llm_evicts_a_resident_big_model_before_reloading():
    gpu = _Gpu(llm_loaded=False)
    b = gpu.budget()
    with b.lease("vlm"):
        gpu.load("vlm")
    with b.lease("llm"):
        gpu.load("llm")
    gpu.engine.release.assert_called_with("vlm")
    assert b.residents() == ["llm"]


def test_two_big_models_in_a_row_evict_the_oldest_only():
    gpu = _Gpu(llm_loaded=False)
    b = gpu.budget()
    with b.lease("vlm"):
        gpu.load("vlm")
    with b.lease("depth"):
        gpu.load("depth")
    with b.lease("flux"):
        gpu.load("flux")
    assert (
        "vlm" not in gpu.used
        and gpu.used["depth"] == 100
        and gpu.used["flux"] == 12_000
    )


def test_the_lease_is_reentrant_and_a_nested_small_lease_fits_next_to_the_held_llm():
    gpu = _Gpu()
    b = gpu.budget()
    with b.lease("llm"):
        with b.lease("depth"):  # OCR -> LLM -> depth dans le même appel, même thread
            gpu.load("depth")
    gpu.llm.unload.assert_not_called()
    assert gpu.used["depth"] == 100 and "llm" in gpu.used


def test_a_held_capability_is_never_evicted_by_a_nested_lease():
    gpu = _Gpu(llm_loaded=False)
    b = gpu.budget()
    with b.lease("vlm"):
        gpu.load("vlm")  # 16 000 résidents, 8 000 libres
        # 12 000 demandés : seul vlm est évincable, et il est tenu
        with pytest.raises(GpuBudgetError, match="flux"):
            with b.lease("flux"):
                pass
    gpu.engine.release.assert_not_called()
    assert "vlm" in gpu.used


def test_an_impossible_capability_is_a_budget_error_not_an_oom():
    gpu = _Gpu()
    with pytest.raises(GpuBudgetError, match="vlm"):
        with GpuBudget(
            8_000,
            gpu.llm,
            gpu.engine,
            mem_free=lambda: 8_000,
            costs=COSTS,
            sleep=lambda s: None,
        ).lease("vlm"):
            pass


def test_a_second_thread_waits_for_the_lock_and_times_out():
    import threading

    gpu = _Gpu()
    b = gpu.budget(lock_timeout_s=0.05)
    entered = threading.Event()
    release = threading.Event()

    def hold():
        with b.lease("xtts"):
            entered.set()
            release.wait(2)

    t = threading.Thread(target=hold)
    t.start()
    entered.wait(2)
    with pytest.raises(GpuBudgetError, match="attente"):
        with b.lease("depth"):
            pass
    release.set()
    t.join(2)


def test_the_journal_records_evictions():
    gpu = _Gpu()
    b = gpu.budget()
    with b.lease("vlm"):
        gpu.load("vlm")
    events = [e["event"] for e in b.journal]
    assert "unload_llm" in events and events[-1] == "load"


def test_noop_budget_never_touches_anything():
    b = NoopGpuBudget()
    with b.lease("vlm"):
        pass
    assert b.residents() == [] and b.journal == []
