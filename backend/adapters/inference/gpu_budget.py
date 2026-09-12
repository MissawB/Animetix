"""Bail VRAM : le L4 en temps partagé entre le LLM résident et les gros modèles.

Voir docs/specs/2026-09-12-gpu-lease-design.md. Une seule règle : un modèle ne
se charge que si la table des coûts dit qu'il tient ; sinon le bail évince,
du plus ancien au plus récent, mixins puis LLM, et attend que la VRAM soit là.
Une capacité tenue par un bail en cours n'est jamais évincée.
"""

from __future__ import annotations

import logging
import threading
import time
from collections import OrderedDict
from contextlib import contextmanager
from typing import Any, Callable, Iterator, Protocol

from core.domain.exceptions import InferenceError
from core.utils.local_models import GPU_PLANNING_CEILING_MB, gpu_cost_mb
from core.utils.security import safe_http_request

logger = logging.getLogger("animetix.inference.gpu_budget")

JOURNAL_SIZE = 200


class GpuBudgetError(InferenceError):
    """Le GPU ne peut pas servir cette capacité maintenant (coût > capacité,
    ou attente du verrou dépassée)."""


class LlmResident:
    """Ce que le bail sait d'Ollama : est-il chargé, et comment le décharger."""

    def __init__(
        self,
        api_base: str,
        model_name: str,
        request: Callable[..., Any] = safe_http_request,
    ) -> None:
        # L'API OpenAI-compatible vit sous /v1 ; /api/ps et /api/generate sont
        # natives, à la racine (même découpage que unified_inference_adapter).
        self.native = api_base.rstrip("/").removesuffix("/v1")
        self.model_name = model_name
        self._request = request
        self.cost_mb = gpu_cost_mb(model_name)

    def is_loaded(self) -> bool:
        """Vrai si Ollama liste le modèle servi dans /api/ps (la seule vérité)."""
        try:
            r = self._request(
                "GET", f"{self.native}/api/ps", timeout=5, allow_internal=True
            )
            models = r.json().get("models", [])
        except Exception as e:  # Ollama absent = rien de chargé
            logger.debug("gpu_budget: /api/ps injoignable (%s)", e)
            return False
        return any(m.get("name") == self.model_name for m in models)

    def unload(self) -> None:
        """keep_alive à 0 : Ollama libère la VRAM du modèle sans l'oublier.

        Un statut d'erreur remonte : safe_http_request ne le vérifie pas, et le
        bail ne doit pas croire déchargé un LLM qu'Ollama a refusé de lâcher.
        """
        r = self._request(
            "POST",
            f"{self.native}/api/generate",
            json={"model": self.model_name, "keep_alive": 0},
            timeout=30,
            allow_internal=True,
        )
        r.raise_for_status()


class Engine(Protocol):
    """Ce que le bail demande au moteur : rendre la VRAM d'une capacité."""

    def release(self, capability: str) -> list[str]: ...


class GpuBudget:
    """Le bail : un verrou réentrant tenu du chargement à la fin de l'inférence.

    `costs` va de la clé de capacité (llm, vlm, flux...) au coût en Mo ; c'est
    l'appelant qui la construit depuis les noms de modèles. Les résidents sont
    ordonnés du plus ancien au plus récent ; l'éviction suit cet ordre en
    sautant ce qu'un bail en cours tient encore.
    """

    def __init__(
        self,
        capacity_mb: int,
        llm: LlmResident | None,
        engine: Engine,
        mem_free: Callable[[], int],
        costs: dict[str, int],
        ceiling_mb: int = GPU_PLANNING_CEILING_MB,
        lock_timeout_s: float = 300.0,
        evict_wait_s: float = 30.0,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.capacity_mb, self.llm, self.engine = capacity_mb, llm, engine
        self._mem_free, self.costs = mem_free, costs
        self.ceiling_mb = min(ceiling_mb, capacity_mb)
        self.lock_timeout_s, self.evict_wait_s = lock_timeout_s, evict_wait_s
        self._sleep, self._clock = sleep, clock
        self._lock = threading.RLock()
        self._residents: OrderedDict[str, int] = OrderedDict()  # plus ancien en premier
        self._held: dict[str, int] = {}  # capacité -> baux en cours (réentrance)
        self.journal: list[dict[str, Any]] = []

    def residents(self) -> list[str]:
        """Capacités chargées, du plus ancien au plus récent."""
        return list(self._residents)

    def _note(self, event: str, capability: str) -> None:
        self.journal.append(
            {
                "t": time.time(),
                "event": event,
                "capability": capability,
                "free_mb": self._mem_free(),
            }
        )
        del self.journal[:-JOURNAL_SIZE]
        logger.info(
            "gpu_budget: %s %s free=%s", event, capability, self.journal[-1]["free_mb"]
        )

    def _need(self, capability: str) -> int:
        try:
            return self.costs[capability]
        except KeyError as e:
            raise GpuBudgetError(f"capacité inconnue du bail : {capability}") from e

    def _sync_llm(self) -> None:
        """Ollama peut avoir déchargé seul (keep_alive) : la vérité est /api/ps."""
        if self.llm is None:
            return
        loaded = self.llm.is_loaded()
        if loaded and "llm" not in self._residents:
            self._residents["llm"] = self.llm.cost_mb
        if not loaded and "llm" in self._residents and not self._held.get("llm"):
            del self._residents["llm"]

    def _evict_oldest(self, keep: str) -> bool | None:
        """Évince le plus ancien résident libre.

        None s'il n'en reste aucun ; sinon vrai si de la VRAM a vraiment été
        rendue, faux pour un fantôme (bail obtenu, mais le chargement de
        l'appelant avait échoué : le moteur ne tenait rien).
        """
        for cap in list(self._residents):
            if cap == keep or self._held.get(cap):
                continue
            if cap == "llm" and self.llm is not None:
                self.llm.unload()
                self._note("unload_llm", cap)
                freed = True
            else:
                freed = bool(self.engine.release(cap))
                self._note("evict", cap)
            del self._residents[cap]
            return freed
        return None

    def _make_room(self, capability: str, need: int) -> None:
        if need > self.ceiling_mb:
            raise GpuBudgetError(
                f"{capability} ({need} Mo) ne tient pas sur ce GPU "
                f"({self.ceiling_mb} Mo planifiables)"
            )
        while self._mem_free() < need:
            freed = self._evict_oldest(keep=capability)
            if freed is None:
                raise GpuBudgetError(
                    f"{capability} : {need} Mo demandés, {self._mem_free()} libres, "
                    "plus rien à évincer"
                )
            if not freed:
                continue  # fantôme : rien n'était en VRAM, rien à attendre
            # La VRAM ne revient pas toujours à l'instant (Ollama décharge en
            # arrière-plan) : on lui laisse evict_wait_s avant d'évincer plus.
            deadline = self._clock() + self.evict_wait_s
            while self._mem_free() < need and self._clock() < deadline:
                self._sleep(0.5)
                self._note("wait", capability)

    @contextmanager
    def lease(self, capability: str) -> Iterator[None]:
        """Tient le GPU pour `capability`, chargement et inférence compris.

        Réentrant dans le même thread (une chaîne OCR -> LLM -> FLUX emboîte
        ses baux) ; un autre thread attend au plus lock_timeout_s.
        """
        if not self._lock.acquire(timeout=self.lock_timeout_s):
            raise GpuBudgetError(
                f"{capability} : attente du GPU dépassée ({self.lock_timeout_s:.0f} s)"
            )
        try:
            self._held[capability] = self._held.get(capability, 0) + 1
            try:
                self._sync_llm()
                if capability in self._residents:
                    self._residents.move_to_end(capability)
                else:
                    need = self._need(capability)
                    self._make_room(capability, need)
                    self._residents[capability] = need
                    self._note("load", capability)
            except GpuBudgetError:
                # Échec avant le chargement : rien n'est en VRAM pour elle.
                self._residents.pop(capability, None)
                self._note("error", capability)
                raise
            yield
        finally:
            if self._held[capability] > 1:
                self._held[capability] -= 1
            else:
                del self._held[capability]
            self._lock.release()


class NoopGpuBudget:
    """Sans CUDA (tests, CPU) : le bail n'existe pas."""

    def __init__(self) -> None:
        self.journal: list[dict[str, Any]] = []

    def residents(self) -> list[str]:
        return []

    @contextmanager
    def lease(self, capability: str) -> Iterator[None]:
        yield


class GpuLeaseMixin:
    """`self.gpu_budget` pour tout mixin de capacité, quel que soit l'hôte.

    `UnifiedInferenceAdapter` pose le vrai bail à la construction. Un hôte qui
    compose un mixin sans passer par lui (`DiffusersAdapter`,
    `AudioTransformersAdapter`, `VisionTransformersAdapter`) trouve ici un
    `NoopGpuBudget` créé à la première lecture et propre à l'instance — jamais
    un attribut de classe : son journal est mutable et serait partagé.
    """

    @property
    def gpu_budget(self) -> GpuBudget | NoopGpuBudget:
        budget = self.__dict__.get("_gpu_budget")
        if budget is None:
            budget = self.__dict__["_gpu_budget"] = NoopGpuBudget()
        return budget

    @gpu_budget.setter
    def gpu_budget(self, value: GpuBudget | NoopGpuBudget) -> None:
        self.__dict__["_gpu_budget"] = value
