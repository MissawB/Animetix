"""Le bail VRAM : ce que LlmResident sait d'Ollama, puis le bail lui-même."""

from unittest.mock import MagicMock, call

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


def test_llm_resident_counts_every_model_ollama_holds():
    # Le garde-fou charge un 1.5B et un 7B à côté du modèle servi (prod,
    # 2026-09-20) : leur VRAM est celle d'Ollama, le bail doit la voir.
    request = MagicMock(
        return_value=_resp(
            {
                "models": [
                    {"name": "qwen2.5:7b-instruct", "size_vram": 5_000 * 1024 * 1024},
                    {"name": "qwen2.5:1.5b-instruct", "size_vram": 1_000 * 1024 * 1024},
                ]
            }
        )
    )
    llm = LlmResident(
        "http://localhost:11434/v1", "qwen2.5:7b-instruct", request=request
    )
    assert llm.is_loaded() is True
    assert llm.resident_mb() == 6_000


def test_llm_resident_is_not_loaded_when_ollama_lists_only_another_model():
    # Le garde-fou seul en VRAM ne fait pas un 27B chargé (régression code-2/3 :
    # le bail n'évinçait rien pour le 27B, Ollama le posait à moitié sur CPU).
    request = MagicMock(return_value=_resp({"models": [{"name": "llama3:latest"}]}))
    llm = LlmResident(
        "http://localhost:11434/v1", "qwen2.5:7b-instruct", request=request
    )
    assert llm.is_loaded() is False
    assert llm.holds_anything() is True
    # Sans `size_vram`, le repli est le coût de la table du modèle servi.
    assert llm.resident_mb() == llm.cost_mb


def test_llm_resident_is_not_loaded_when_ollama_lists_nothing():
    request = MagicMock(return_value=_resp({"models": []}))
    llm = LlmResident(
        "http://localhost:11434/v1", "qwen2.5:7b-instruct", request=request
    )
    assert llm.is_loaded() is False
    assert llm.holds_anything() is False
    assert llm.resident_mb() == 0


def test_llm_resident_unloads_every_loaded_model_with_keep_alive_zero():
    def _answer(method, url, **kwargs):
        if url.endswith("/api/ps"):
            return _resp(
                {
                    "models": [
                        {"name": "qwen2.5:7b-instruct"},
                        {"name": "qwen2.5:1.5b-instruct"},
                    ]
                }
            )
        return _resp({"done": True})

    request = MagicMock(side_effect=_answer)
    LlmResident(
        "http://localhost:11434/v1", "qwen2.5:7b-instruct", request=request
    ).unload()
    posts = [c for c in request.call_args_list if c.args[0] == "POST"]
    assert [c.args[1] for c in posts] == ["http://localhost:11434/api/generate"] * 2
    assert [c.kwargs["json"] for c in posts] == [
        {"model": "qwen2.5:7b-instruct", "keep_alive": 0},
        {"model": "qwen2.5:1.5b-instruct", "keep_alive": 0},
    ]


def test_llm_resident_unloads_the_served_model_when_ps_lists_nothing():
    def _answer(method, url, **kwargs):
        if url.endswith("/api/ps"):
            return _resp({"models": []})
        return _resp({"done": True})

    request = MagicMock(side_effect=_answer)
    LlmResident(
        "http://localhost:11434/v1", "qwen2.5:7b-instruct", request=request
    ).unload()
    posts = [c for c in request.call_args_list if c.args[0] == "POST"]
    assert [c.kwargs["json"] for c in posts] == [
        {"model": "qwen2.5:7b-instruct", "keep_alive": 0}
    ]


def test_llm_resident_knows_its_cost():
    assert (
        LlmResident("http://x/v1", "qwen2.5:7b-instruct", request=MagicMock()).cost_mb
        == 5_000
    )


def test_llm_resident_unload_raises_when_ollama_answers_an_error():
    r = _resp({"error": "model not found"}, status=404)
    r.raise_for_status.side_effect = RuntimeError("404 Not Found")
    llm = LlmResident(
        "http://localhost:11434/v1",
        "qwen2.5:7b-instruct",
        request=MagicMock(return_value=r),
    )
    with pytest.raises(RuntimeError, match="404"):
        llm.unload()


# --- Le bail lui-même ---------------------------------------------------------

COSTS = {
    "llm": 17_700,
    "vlm": 16_000,
    "flux": 12_000,
    "sdxl_turbo": 7_000,
    "xtts": 2_000,
    "depth": 100,
}


class _Clock:
    """Horloge factice : n'avance que quand le bail dort."""

    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t

    def sleep(self, s):
        self.t += s


class _Gpu:
    """Faux GPU : la VRAM libre suit ce que le bail charge et évince.

    `unload_delay_s` : Ollama rend la VRAM du LLM avec ce retard (horloge factice).
    """

    def __init__(
        self, capacity=24_000, llm_loaded=True, unload_delay_s=0.0, unload_ramp_s=0.0
    ):
        self.capacity, self.used = capacity, {}
        self.clock = _Clock()
        self.sleep = MagicMock(side_effect=self.clock.sleep)
        self._unload_delay_s = unload_delay_s
        # `unload_ramp_s` : la VRAM du LLM revient progressivement (linéaire)
        # sur cette durée à partir du déchargement, au lieu de d'un seul coup.
        self._unload_ramp_s = unload_ramp_s
        self._ramp_started_at = None
        self._llm_back_at = None
        self.llm = MagicMock()
        self.llm.cost_mb = COSTS["llm"]
        # /api/ps et size_vram suivent la VRAM réelle (après `free()`, qui
        # applique le retard de déchargement).
        self.llm.resident_mb.side_effect = lambda: (
            self.free(),
            self.used.get("llm", 0),
        )[1]
        self.llm.is_loaded.side_effect = lambda: (self.free(), "llm" in self.used)[1]
        self.llm.holds_anything.side_effect = lambda: (
            self.free(),
            "llm" in self.used or "guardrail" in self.used,
        )[1]
        self.llm.unload.side_effect = self._unload_llm
        if llm_loaded:
            self.used["llm"] = COSTS["llm"]
        self.engine = MagicMock()
        self.engine.release.side_effect = lambda cap: (
            [cap] if self.used.pop(cap, None) else []
        )

    def _unload_llm(self):
        if self._unload_ramp_s:
            self._ramp_started_at = self.clock.t
        elif self._unload_delay_s:
            self._llm_back_at = self.clock.t + self._unload_delay_s
        else:
            self.used.pop("llm", None)

    def free(self):
        if self._llm_back_at is not None and self.clock.t >= self._llm_back_at:
            self.used.pop("llm", None)
            self._llm_back_at = None
        if self._ramp_started_at is not None and "llm" in self.used:
            fraction = min(
                1.0, (self.clock.t - self._ramp_started_at) / self._unload_ramp_s
            )
            self.used["llm"] = int(COSTS["llm"] * (1.0 - fraction))
            if fraction >= 1.0:
                del self.used["llm"]
                self._ramp_started_at = None
        return self.capacity - sum(self.used.values())

    def budget(self, **kw):
        return GpuBudget(
            self.capacity,
            self.llm,
            self.engine,
            mem_free=self.free,
            costs=COSTS,
            sleep=self.sleep,
            clock=self.clock,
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


def test_a_failed_llm_unload_keeps_the_llm_among_the_residents():
    gpu = _Gpu()
    gpu.llm.unload.side_effect = RuntimeError("ollama 500")
    b = gpu.budget()
    with pytest.raises(RuntimeError, match="500"):
        with b.lease("vlm"):
            pass
    assert b.residents() == ["llm"] and "llm" in gpu.used


def test_the_lease_waits_for_vram_that_ollama_returns_late():
    gpu = _Gpu(unload_delay_s=1.0)  # la VRAM du LLM revient après deux sommeils
    b = gpu.budget(evict_wait_s=5.0)
    with b.lease("vlm"):
        gpu.load("vlm")
    waits = [e for e in b.journal if e["event"] == "wait"]
    assert len(waits) == 1  # UNE ligne par éviction, jamais une par sondage
    assert waits[0]["waited_s"] == 1.0 and waits[0]["freed_mb"] == COSTS["llm"]
    assert gpu.sleep.call_count == 2 and gpu.used["vlm"] == 16_000


def test_an_eviction_that_frees_nothing_stops_after_settle_s_not_evict_wait_s():
    """Mesuré sur le poste : un pipeline diffusers déchargé sur le CPU tient
    ~0 Mo en VRAM ; l'évincer ne fera jamais remonter `mem_free`, et le bail
    brûlait quand même les 30 s d'`evict_wait_s`, trois fois de suite."""
    gpu = _Gpu(llm_loaded=False)
    b = gpu.budget(evict_wait_s=30.0, settle_s=2.0)
    with b.lease("vlm"):
        gpu.load("vlm")
    with b.lease("depth"):
        gpu.load("depth")  # résidents : vlm (16 000), depth (100) ; libre 7 900
    # `flux` (12 000) : le bail évince vlm, mais cette VRAM ne revient pas
    # (le faux moteur dit « libéré » sans rendre la mémoire).
    gpu.engine.release.side_effect = lambda cap: [cap]
    with pytest.raises(GpuBudgetError, match="plus rien à évincer"):
        with b.lease("flux"):
            pass  # pragma: no cover
    # Deux évictions (vlm, depth), chacune sondée 2 s (4 × 0,5 s), pas 30 s.
    assert gpu.sleep.call_count == 8
    assert gpu.clock.t == 4.0
    waits = [e for e in b.journal if e["event"] == "wait"]
    assert [w["waited_s"] for w in waits] == [2.0, 2.0]
    assert [w["freed_mb"] for w in waits] == [0, 0]


def test_vram_that_keeps_rising_is_waited_for_beyond_settle_s():
    """Ollama rend les 17,7 Go d'un 27B par morceaux : tant que `mem_free`
    monte, le bail attend (jusqu'au plafond `evict_wait_s`) au lieu de
    conclure au bout de `settle_s` qu'elle ne reviendra pas."""
    # 18 000 Mo : 300 libres à côté du LLM ; la VRAM du LLM revient linéairement
    # sur 3 s (> settle_s), et les 16 000 du VLM ne tiennent qu'à la fin.
    gpu = _Gpu(capacity=18_000, unload_ramp_s=3.0)
    b = gpu.budget(evict_wait_s=30.0, settle_s=2.0)
    with b.lease("vlm"):
        gpu.load("vlm")
    assert gpu.used == {"vlm": 16_000}
    assert gpu.clock.t == 3.0 and gpu.sleep.call_count == 6
    waits = [e for e in b.journal if e["event"] == "wait"]
    assert len(waits) == 1
    assert waits[0]["waited_s"] == 3.0 and waits[0]["freed_mb"] == COSTS["llm"]


def test_exactly_one_wait_entry_per_eviction_with_its_measurements():
    gpu = _Gpu(unload_delay_s=3.0)
    b = gpu.budget(evict_wait_s=2.0, settle_s=2.0)
    with b.lease("xtts"):
        gpu.load("xtts")
    with b.lease("vlm"):  # llm évincé (VRAM à t=3, attente plafonnée à 2), puis xtts
        gpu.load("vlm")
    waits = [e for e in b.journal if e["event"] == "wait"]
    assert [w["capability"] for w in waits] == ["vlm", "vlm"]
    assert all({"t", "free_mb", "waited_s", "freed_mb"} <= set(w) for w in waits)
    assert waits[0]["waited_s"] == 2.0 and waits[0]["freed_mb"] == 0
    # 2e éviction (xtts, rendu aussitôt) : encore 1 s d'attente avant que la
    # VRAM du LLM ne revienne (t=3) ; le gain mesuré cumule les deux.
    assert waits[1]["waited_s"] == 1.0
    assert waits[1]["freed_mb"] == COSTS["xtts"] + COSTS["llm"]


def test_when_the_wait_expires_the_next_oldest_resident_is_evicted():
    gpu = _Gpu(unload_delay_s=3.0)
    b = gpu.budget(evict_wait_s=2.0)
    with b.lease("xtts"):
        gpu.load("xtts")  # résidents : llm (plus ancien), xtts
    with b.lease(
        "vlm"
    ):  # llm déchargé à t=0, VRAM à t=3 ; attente jusqu'à t=2 seulement
        gpu.load("vlm")
    gpu.engine.release.assert_called_once_with("xtts")
    assert gpu.used == {"vlm": 16_000} and b.residents() == ["vlm"]


def test_evicting_a_phantom_resident_does_not_wait_for_vram():
    gpu = _Gpu(llm_loaded=False)
    b = gpu.budget()
    with b.lease("depth"):
        pass  # bail obtenu mais jamais chargé (OOM côté appelant) : fantôme
    with b.lease("vlm"):
        gpu.load("vlm")
    with b.lease("flux"):  # 12 000 demandés, 8 000 libres
        gpu.load("flux")
    assert gpu.engine.release.call_args_list == [call("depth"), call("vlm")]
    gpu.sleep.assert_not_called()
    assert gpu.used == {"flux": 12_000}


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


# --- Le bail du processus et son registre d'hôtes ----------------------------
#
# Mesuré le 2026-09-12 : FateZero tourne sur le `DiffusersAdapter` du conteneur
# web, pas sur Unified ; avec un no-op privé par hôte, il chargeait son pipeline
# hors bail, à côté du 7B résident, et faisait OOM. D'où UN bail par processus.


@pytest.fixture(autouse=True)
def _fresh_process_budget():
    from adapters.inference.gpu_budget import reset_process_budget

    reset_process_budget()
    yield
    reset_process_budget()


def _cuda(monkeypatch, free_mb=6_000, total_mb=8_000):
    monkeypatch.setattr("torch.cuda.is_available", lambda: True)
    monkeypatch.setattr(
        "torch.cuda.mem_get_info", lambda: (free_mb * 2**20, total_mb * 2**20)
    )


def test_process_budget_is_built_once_per_process(monkeypatch):
    from adapters.inference.gpu_budget import HostRegistry, process_budget

    _cuda(monkeypatch)
    a = process_budget(model_name="qwen2.5:7b-instruct")
    b = process_budget(model_name="qwen2.5:7b-instruct")
    assert a is b
    assert isinstance(a, GpuBudget)
    assert isinstance(a.engine, HostRegistry)
    assert a.capacity_mb == 8_000 and a._mem_free() == 6_000
    assert a.llm is not None and a.llm.model_name == "qwen2.5:7b-instruct"


def test_reset_process_budget_hands_out_a_new_one(monkeypatch):
    from adapters.inference.gpu_budget import process_budget, reset_process_budget

    _cuda(monkeypatch)
    a = process_budget(model_name="qwen2.5:7b-instruct")
    reset_process_budget()
    assert process_budget(model_name="qwen2.5:7b-instruct") is not a


def test_process_budget_without_cuda_is_a_noop(monkeypatch):
    from adapters.inference.gpu_budget import process_budget

    monkeypatch.setattr("torch.cuda.is_available", lambda: False)
    assert isinstance(process_budget(model_name="qwen2.5:7b-instruct"), NoopGpuBudget)


def test_process_budget_never_talks_to_ollama_when_built(monkeypatch):
    """Seul `lease()` interroge /api/ps : construire le bail au démarrage du
    processus ne doit pas réveiller (ni attendre) Ollama."""
    from adapters.inference import gpu_budget as module

    _cuda(monkeypatch)
    request = MagicMock(side_effect=AssertionError("appel réseau à la construction"))
    monkeypatch.setattr(module, "safe_http_request", request)
    module.process_budget(model_name="qwen2.5:7b-instruct")
    request.assert_not_called()


class _Host:
    """Un hôte minimal : `release(cap)` rend les attributs libérés."""

    def __init__(self, freed):
        self.freed = freed
        self.calls = []

    def release(self, capability):
        self.calls.append(capability)
        return list(self.freed)


class DiffusersHost(_Host):
    pass


class VisionHost(_Host):
    pass


def test_registry_releases_on_every_live_host_and_names_who_freed_what():
    from adapters.inference.gpu_budget import HostRegistry

    reg = HostRegistry()
    d, v = DiffusersHost(["_video_pipe"]), VisionHost([])
    reg.register(d)
    reg.register(v)
    reg.register(d)  # idempotent : pas de double éviction
    assert reg.release("sdxl_turbo") == ["DiffusersHost._video_pipe"]
    assert d.calls == ["sdxl_turbo"] and v.calls == ["sdxl_turbo"]


def test_registry_survives_a_registration_from_another_thread_mid_iteration():
    """Un premier `gpu_budget` lu par un autre thread inscrit un hôte pendant
    qu'une éviction parcourt le registre : sans verrou, « dictionary changed
    size during iteration ». Déterministe : le verrou doit être tenu pendant
    `hosts()`, et `register` l'attend."""
    import threading

    from adapters.inference.gpu_budget import HostRegistry

    reg = HostRegistry()
    keep = DiffusersHost(["pipe"])
    reg.register(keep)
    assert isinstance(reg._lock, type(threading.Lock()))
    seen_locked: list[bool] = []
    original_values = reg._hosts.values

    def _values_while_checking_lock():
        seen_locked.append(reg._lock.locked())
        return original_values()

    reg._hosts.values = _values_while_checking_lock  # type: ignore[method-assign]
    hosts = reg.hosts()
    assert hosts == [keep] and seen_locked == [True]

    # Et le cas réel : 1 000 inscriptions concurrentes pendant les parcours.
    reg._hosts.values = original_values  # type: ignore[method-assign]
    extras = [VisionHost([]) for _ in range(1_000)]
    errors: list[BaseException] = []

    def _register_all():
        try:
            for host in extras:
                reg.register(host)
        except BaseException as e:  # pragma: no cover - ne doit pas arriver
            errors.append(e)

    t = threading.Thread(target=_register_all)
    t.start()
    for _ in range(1_000):
        reg.hosts()
    t.join()
    assert errors == [] and keep in reg.hosts()


def test_registry_forgets_a_collected_host():
    import gc

    from adapters.inference.gpu_budget import HostRegistry

    reg = HostRegistry()
    keep = DiffusersHost(["pipe"])
    reg.register(keep)
    reg.register(VisionHost(["_depth_pipeline"]))  # jeté aussitôt
    gc.collect()
    assert reg.release("flux") == ["DiffusersHost.pipe"]


def test_capability_costs_has_the_thirteen_keys_and_reads_the_table():
    from adapters.inference.gpu_budget import capability_costs

    costs = capability_costs("qwen2.5:7b-instruct")
    assert set(costs) == {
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
    assert costs["llm"] == 5_000
    assert all(v > 0 for v in costs.values())


# --- VRAM orpheline : un chargement qui tombe après avoir alloué -----------------


def test_a_failed_fresh_load_is_not_left_resident_and_its_orphan_vram_is_reclaimed():
    """Mesuré sur le L4 (2026-09-17) : le chargeur img2img de FLUX tombe au
    tokenizer APRÈS avoir posé ~20 Go de modules nf4 ; `flux` restait résident,
    la VRAM n'appartenait plus à personne, et le 27B ne pouvait plus revenir
    (« plus rien à évincer ») jusqu'au redémarrage du service."""
    gpu = _Gpu()
    reclaim = MagicMock(side_effect=lambda: gpu.used.pop("garbage", None))
    budget = gpu.budget(release_garbage=reclaim)

    with pytest.raises(RuntimeError):
        with budget.lease("flux"):
            gpu.used["garbage"] = 20_000  # ce que le chargeur a posé avant de tomber
            raise RuntimeError("Cannot instantiate this tokenizer")

    assert "flux" not in budget.residents()
    reclaim.assert_called_once()
    assert budget.journal[-1]["event"] == "error"
    assert budget.journal[-1]["capability"] == "flux"
    # Et le 27B revient : la VRAM orpheline a bien été rendue.
    with budget.lease("llm"):
        gpu.load("llm")
    assert "llm" in budget.residents()


def test_a_failure_on_an_already_resident_capability_keeps_it_resident():
    gpu = _Gpu()
    reclaim = MagicMock()
    budget = gpu.budget(release_garbage=reclaim)
    with budget.lease("depth"):
        gpu.load("depth")
    with pytest.raises(RuntimeError):
        with budget.lease("depth"):
            raise RuntimeError("inférence ratée, le modèle est toujours là")
    assert "depth" in budget.residents()
    reclaim.assert_not_called()


def test_when_nothing_is_evictable_the_budget_reclaims_garbage_before_giving_up():
    """VRAM tenue par personne (fuite d'un chargement raté avant que le bail ne
    la traque) : avant de refuser, le bail passe le ramasse-miettes et le cache
    CUDA, et ne refuse que si ça ne rend rien."""
    gpu = _Gpu(llm_loaded=False)
    gpu.used["garbage"] = 22_000
    reclaim = MagicMock(side_effect=lambda: gpu.used.pop("garbage", None))
    budget = gpu.budget(release_garbage=reclaim)

    with budget.lease("llm"):
        gpu.load("llm")

    reclaim.assert_called_once()
    assert [e["event"] for e in budget.journal][:2] == ["reclaim", "load"]
    assert budget.journal[0]["freed_mb"] == 22_000


def test_reclaiming_nothing_is_still_a_budget_error():
    gpu = _Gpu(llm_loaded=False)
    gpu.used["garbage"] = 22_000
    budget = gpu.budget(release_garbage=MagicMock())
    with pytest.raises(GpuBudgetError, match="plus rien à évincer"):
        with budget.lease("llm"):
            pass


# --- VRAM orpheline : le bail sait qu'il est coincé et le dit ------------------


def test_wedged_callback_fires_with_the_orphan_amount_when_nothing_evictable_remains():
    """Prod, 2026-09-19 21:19 : après l'éviction du VLM vidéo, la VRAM libre
    restait à 5 450 Mo (16 Go jamais rendus), puis le 27B ne revenait plus —
    « reclaim 0 / error » à chaque appel, l'instance coincée jusqu'à sa veille."""
    gpu = _Gpu(llm_loaded=False)
    gpu.used["orphelin"] = 16_000  # de la VRAM que personne ne tient
    seen = []
    b = gpu.budget(on_wedged=lambda cap, need, free: seen.append((cap, need, free)))
    with pytest.raises(GpuBudgetError):
        with b.lease("llm"):
            pass  # jamais atteint
    assert seen == [("llm", COSTS["llm"], 24_000 - 16_000)]
    assert b.orphan_mb() == 16_000
    assert any(e["event"] == "wedged" for e in b.journal)


def test_no_callback_no_crash_when_wedged():
    gpu = _Gpu(llm_loaded=False)
    gpu.used["orphelin"] = 16_000
    b = gpu.budget()
    with pytest.raises(GpuBudgetError):
        with b.lease("llm"):
            pass


def test_the_process_exit_hook_only_exits_above_the_orphan_threshold(monkeypatch):
    from adapters.inference import gpu_budget as mod

    exits = []
    monkeypatch.setattr(mod.os, "_exit", lambda code: exits.append(code))
    monkeypatch.setattr(mod, "WEDGED_EXIT_ORPHAN_MB", 4_000)
    gpu = _Gpu(llm_loaded=False)
    gpu.used["orphelin"] = 500  # sous le seuil : journal seul
    b = gpu.budget()
    monkeypatch.setattr(mod, "_process_budget", b)
    mod._exit_when_wedged("llm", COSTS["llm"], gpu.free())
    assert exits == []
    gpu.used["orphelin"] = 16_000
    mod._exit_when_wedged("llm", COSTS["llm"], gpu.free())
    assert exits == [3]


def test_dropping_a_torch_module_parks_it_on_the_cpu_first():
    import torch
    from adapters.inference.gpu_budget import GpuLeaseMixin

    class _Host(GpuLeaseMixin):
        pass

    host = _Host()
    model = torch.nn.Linear(2, 2)
    # Un modèle dispatché par accelerate refuse `.to()` : le stationnement
    # doit passer par les tenseurs eux-mêmes.
    model.hf_device_map = {"": 0}

    def _refuse(*_a, **_k):
        raise RuntimeError("You shouldn't move a model that is dispatched")

    model.to = _refuse  # type: ignore[method-assign]
    host._video_vlm = model
    keep = model  # une référence qui survit, comme en prod
    assert host._drop_capability("video_vlm") == ["_video_vlm"]
    assert all(p.device.type == "cpu" for p in keep.parameters())
    assert getattr(host, "_video_vlm", None) is None


def test_holders_of_names_the_object_behind_the_dict_that_holds_a_tensor():
    import torch
    from adapters.inference.gpu_budget import holders_of

    class _Owner:
        def __init__(self):
            self.weight = torch.zeros(1024, 1024)  # 4 Mo, dans le __dict__

    owner = _Owner()
    loose = {"cache": torch.zeros(256, 1024)}  # 1 Mo, un dict sans propriétaire nommé
    holders = holders_of([owner.weight, loose["cache"]])
    names = {name: (n, mb) for name, n, mb in holders}
    assert names["_Owner"] == (1, 4)
    assert names["dict"] == (1, 1)
    assert holders[0][0] == "_Owner"  # le plus lourd d'abord


def test_the_cuda_report_is_a_sentence_even_without_a_gpu():
    from adapters.inference.gpu_budget import cuda_memory_report

    report = cuda_memory_report()
    assert isinstance(report, str) and report


def test_emptying_the_cache_clears_the_cublas_workspaces_first(monkeypatch):
    import torch
    from adapters.inference import gpu_budget

    order: list[str] = []
    monkeypatch.setattr(torch.cuda, "is_available", lambda: True)
    monkeypatch.setattr(torch.cuda, "empty_cache", lambda: order.append("empty"))
    monkeypatch.setattr(
        torch._C,
        "_cuda_clearCublasWorkspaces",
        lambda: order.append("clear"),
        raising=False,
    )
    gpu_budget._empty_cuda_cache()
    assert order == ["clear", "empty"]


def test_segments_summary_shows_the_big_nearly_empty_segment_first():
    from adapters.inference.gpu_budget import segments_summary

    mb = 1024 * 1024
    snapshot = [
        {"total_size": 512 * mb, "blocks": []},
        {
            "total_size": 15534 * mb,
            "blocks": [
                {"size": 8 * mb, "state": "active_allocated"},
                {"size": 15526 * mb, "state": "inactive"},
            ],
        },
    ]
    assert segments_summary(snapshot) == "15534 Mo (actif 8 Mo), 512 Mo (actif 0 Mo)"


def test_the_lease_waits_for_ollama_to_finish_unloading_before_measuring():
    """Ollama décharge en arrière-plan, gros modèle en dernier : mesurer la VRAM
    2 s après l'ordre disait « orphelin » et tuait le brain (prod, 2026-09-20)."""
    gpu = _Gpu(llm_loaded=True, unload_delay_s=6.0)
    budget = gpu.budget(settle_s=2.0, evict_wait_s=30.0)
    with budget.lease("vlm"):
        gpu.load("vlm")
    assert budget.residents() == ["vlm"]
    assert not any(e["event"] in ("wedged", "reclaim") for e in budget.journal)
    # Attendu ~6 s (Ollama), pas 30 (le plafond).
    assert 6.0 <= gpu.clock.t < 12.0


def test_vram_ollama_still_declares_is_not_orphan():
    gpu = _Gpu(llm_loaded=True)
    budget = gpu.budget()
    # Le bail ne compte plus le LLM, mais Ollama le liste encore (déchargement
    # en cours) : rien d'orphelin.
    budget._residents.clear()
    assert budget.orphan_mb() == 0


def test_stray_ollama_models_are_unloaded_when_nothing_else_can_be_evicted():
    """Le 27B n'est pas chargé, mais le garde-fou (7B + 1.5B) tient 5 640 Mo
    dans Ollama : un modèle qui a besoin de cette place les fait décharger au
    lieu de conclure « plus rien à évincer » (prod, 2026-09-20)."""
    gpu = _Gpu(capacity=20_000, llm_loaded=False)
    gpu.used["guardrail"] = 5_640  # tenu par Ollama, hors bail : 14 360 libres

    def _unload_all():
        gpu.used.pop("llm", None)
        gpu.used.pop("guardrail", None)

    gpu.llm.unload.side_effect = _unload_all
    b = gpu.budget()
    with b.lease("vlm"):  # 16 000 Mo : le garde-fou doit partir
        gpu.load("vlm")
    gpu.llm.unload.assert_called_once()
    assert "guardrail" not in gpu.used and gpu.used["vlm"] == COSTS["vlm"]
    assert [e["event"] for e in b.journal if e["event"] == "unload_llm"] == [
        "unload_llm"
    ]
    assert not any(e["event"] in ("reclaim", "wedged") for e in b.journal)


def test_a_llm_lease_trusts_ollama_over_a_stale_resident_entry():
    """Une modération 7B a posé « llm » résident ; le 27B servi n'est pas
    chargé : le bail doit faire de la place pour lui, pas le croire chargé."""
    gpu = _Gpu(capacity=24_000, llm_loaded=False)
    b = gpu.budget()
    gpu.used["vlm"] = COSTS["vlm"]  # 16 000 résidents (un lab vision)
    b._residents["vlm"] = COSTS["vlm"]
    b._residents["llm"] = 4_528  # posé par le 7B, qu'Ollama ne liste plus
    with b.lease("llm"):
        gpu.used["llm"] = COSTS["llm"]
    gpu.engine.release.assert_called_once_with("vlm")
    assert b.residents() == ["llm"]


def test_an_offloaded_resident_makes_room_again_when_the_llm_came_back():
    """klein (offload CPU) est résident mais ne garde rien en VRAM ; le 27B est
    rechargé à côté (scénario), puis l'image demande la place : le bail doit
    décharger le 27B au lieu de laisser l'inférence finir en CUDA OOM (prod,
    2026-09-24)."""
    gpu = _Gpu(capacity=24_000, llm_loaded=False)
    b = gpu.budget()
    with b.lease("flux"):
        gpu.load("flux")
    gpu.used.pop("flux")  # offload : rien en VRAM au repos
    with b.lease("llm"):
        gpu.used["llm"] = COSTS["llm"]
    assert b.residents() == ["flux", "llm"]
    with b.lease("flux"):
        pass
    gpu.llm.unload.assert_called_once()
    assert "llm" not in gpu.used
    assert any(e["event"] == "reclaim_offloaded" for e in b.journal)


def test_a_resident_that_holds_its_vram_is_not_re_reserved():
    """Un résident qui garde sa VRAM (VLM sur GPU) n'est pas concerné."""
    gpu = _Gpu(capacity=24_000, llm_loaded=True)
    b = gpu.budget()
    with b.lease("xtts"):
        gpu.load("xtts")
    with b.lease("xtts"):
        pass
    gpu.llm.unload.assert_not_called()


def test_evicting_a_small_model_after_the_llm_came_back_does_not_wait_for_ollama():
    """Un déchargement du 27B passé, puis son retour : l'éviction d'un petit
    modèle ne doit pas attendre qu'Ollama « finisse de décharger » un 27B
    qui est en service (30 s perdues sur le S2S en prod, 2026-09-24)."""
    gpu = _Gpu(capacity=24_000, llm_loaded=True)
    b = gpu.budget(settle_s=2.0, evict_wait_s=30.0)
    with b.lease("vlm"):  # évince le 27B (indicateur levé)
        gpu.load("vlm")
    with b.lease("llm"):  # le 27B revient, le VLM part
        gpu.used["llm"] = COSTS["llm"]
    with b.lease("xtts"):  # tient à côté : rien
        gpu.load("xtts")
    assert b.llm.is_loaded()  # le 27B est en service
    b._residents.move_to_end("llm")  # XTTS devient le plus ancien : c'est lui qui part
    t0 = gpu.clock.t
    gpu.engine.release.side_effect = lambda cap: [cap]  # rendu sans VRAM qui bouge
    assert b._evict_oldest(keep="depth") is True
    assert "xtts" not in b.residents() and "llm" in b.residents()
    b._settle("depth", 10**9, gpu.free())
    assert gpu.clock.t - t0 < 5.0
