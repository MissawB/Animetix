"""Bail VRAM : le L4 en temps partagé entre le LLM résident et les gros modèles.

Voir docs/specs/2026-09-12-gpu-lease-design.md. Une seule règle : un modèle ne
se charge que si la table des coûts dit qu'il tient ; sinon le bail évince,
du plus ancien au plus récent, mixins puis LLM, et attend que la VRAM soit là.
Une capacité tenue par un bail en cours n'est jamais évincée.

Le bail existe UNE fois par processus (`process_budget`) et tous les hôtes qui
composent un mixin de capacité le partagent, par `GpuLeaseMixin.gpu_budget` :
mesuré le 2026-09-12, FateZero tourne sur le `DiffusersAdapter` du conteneur
web, pas sur Unified, et un no-op privé par hôte le laissait charger hors bail,
à côté du 7B résident, jusqu'à l'OOM.
"""

from __future__ import annotations

import logging
import os
import threading
import time
import weakref
from collections import OrderedDict
from contextlib import contextmanager
from typing import Any, Callable, Iterable, Iterator, Protocol

from core.domain.exceptions import InferenceError
from core.utils.local_models import (
    DIFFUSION_QUANT,
    GPU_PLANNING_CEILING_MB,
    LLM_OLLAMA_MODEL,
    LOCAL_DIFFUSION_MODEL_ID,
    LOCAL_VIDEO_DIFFUSION_MODEL,
    LOCAL_VIDEO_VLM_MODEL,
    RERANKER_MODEL,
    gpu_cost_mb,
)
from core.utils.security import safe_http_request

logger = logging.getLogger("animetix.inference.gpu_budget")

JOURNAL_SIZE = 200


class GpuBudgetError(InferenceError):
    """Le GPU ne peut pas servir cette capacité maintenant (coût > capacité,
    ou attente du verrou dépassée)."""


class LlmResident:
    """Ce que le bail sait d'Ollama : ce qu'il tient en VRAM, et comment le décharger.

    TOUT ce qu'Ollama a chargé compte, pas seulement le modèle servi : le
    garde-fou à deux étages charge un 1.5B puis un 7B à côté du 27B (mesuré en
    prod le 2026-09-20 : 1 Go puis 2,4 Go sur GPU, le 7B à moitié sur CPU),
    et un bail qui ne voyait que le 27B les comptait en VRAM orpheline et ne
    les déchargeait jamais. `/api/ps` publie `size_vram` par modèle : c'est la
    mesure, la table des coûts n'est plus qu'un repli.
    """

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

    def loaded(self) -> list[dict[str, Any]]:
        """Les modèles qu'Ollama liste dans /api/ps (la seule vérité)."""
        try:
            r = self._request(
                "GET", f"{self.native}/api/ps", timeout=5, allow_internal=True
            )
            return list(r.json().get("models", []))
        except Exception as e:  # Ollama absent = rien de chargé
            logger.debug("gpu_budget: /api/ps injoignable (%s)", e)
            return []

    def is_loaded(self) -> bool:
        """Vrai si Ollama liste le modèle SERVI. Pas « un modèle quelconque » :
        avec cette lecture-là (code-2/3, 2026-09-20), le 7B du garde-fou seul
        faisait croire le 27B chargé, le bail n'évinçait rien pour lui, et
        Ollama le posait à moitié sur le CPU (modération à 11-19 s)."""
        return any(m.get("name") == self.model_name for m in self.loaded())

    def holds_anything(self) -> bool:
        """Vrai dès qu'Ollama tient un modèle, quel qu'il soit (garde-fou)."""
        return bool(self.loaded())

    def resident_mb(self) -> int:
        """La VRAM qu'Ollama tient, mesurée (`size_vram`) ; à défaut, le coût
        de la table pour le modèle servi."""
        models = self.loaded()
        measured = sum(int(m.get("size_vram") or 0) for m in models)
        if measured > 0:
            return measured // (1024 * 1024)
        return self.cost_mb if models else 0

    def unload(self) -> None:
        """keep_alive à 0 pour chaque modèle chargé : Ollama libère la VRAM
        sans les oublier. Rien de listé : on décharge le modèle servi quand
        même (Ollama a pu ne pas répondre à /api/ps).

        Un statut d'erreur remonte : safe_http_request ne le vérifie pas, et le
        bail ne doit pas croire déchargé un LLM qu'Ollama a refusé de lâcher.
        """
        names = [m.get("name") for m in self.loaded() if m.get("name")]
        for name in names or [self.model_name]:
            r = self._request(
                "POST",
                f"{self.native}/api/generate",
                json={"model": name, "keep_alive": 0},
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
        settle_s: float = 2.0,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
        release_garbage: Callable[[], None] | None = None,
        on_wedged: Callable[[str, int, int], None] | None = None,
        offloaded: frozenset[str] = frozenset({"flux", "sdxl_turbo"}),
    ) -> None:
        self.capacity_mb, self.llm, self.engine = capacity_mb, llm, engine
        # Capacités dont le pipeline tourne avec `enable_model_cpu_offload` :
        # résidentes pour le bail, elles ne gardent AUCUNE VRAM au repos et en
        # reprennent à chaque inférence. Mesuré en prod le 2026-09-24 : klein
        # « résident », le 27B rechargé à côté pour un scénario de fusion, puis
        # l'image de la même fusion en CUDA OOM (34 Mo libres) — le bail ne
        # refaisait pas de place pour un résident. Leur bail vérifie donc la
        # place libre à chaque fois.
        self.offloaded = offloaded
        # Ramasse-miettes + cache CUDA : rend la VRAM que plus personne ne tient
        # (un chargeur tombé après avoir alloué). Injectable pour les tests.
        self._release_garbage = release_garbage or _empty_cuda_cache
        # Quand plus rien n'est évincible et que la VRAM manque encore, elle
        # est orpheline : le processus ne peut plus la rendre. Mesuré en prod
        # le 2026-09-19 (21:19) : après l'éviction du VLM vidéo, 5 450 Mo
        # libres pour 16 Go déclarés rendus, puis le 27B n'est jamais revenu
        # (« reclaim 0 / error » à chaque appel) — l'instance restait coincée
        # jusqu'à sa veille. Le rappel décide (journal, ou sortie du processus
        # pour que Cloud Run relance une instance propre).
        self._on_wedged = on_wedged
        self._mem_free, self.costs = mem_free, costs
        self.ceiling_mb = min(ceiling_mb, capacity_mb)
        self.lock_timeout_s, self.evict_wait_s = lock_timeout_s, evict_wait_s
        # Après une éviction : plafond d'attente (`evict_wait_s`) et arrêt
        # anticipé dès que la VRAM libre n'a plus bougé depuis `settle_s`.
        self.settle_s = settle_s
        self._llm_unloading = False
        self._sleep, self._clock = sleep, clock
        self._lock = threading.RLock()
        self._residents: OrderedDict[str, int] = OrderedDict()  # plus ancien en premier
        self._held: dict[str, int] = {}  # capacité -> baux en cours (réentrance)
        self.journal: list[dict[str, Any]] = []

    def residents(self) -> list[str]:
        """Capacités chargées, du plus ancien au plus récent."""
        return list(self._residents)

    def held_mb(self) -> dict[str, int]:
        """La VRAM que le bail attribue à chaque résident (instantané, sans
        prendre le verrou : un bail tenu par une génération en cours ne doit
        pas bloquer une lecture). `ollama_mb()` donne la mesure fraîche."""
        return dict(self._residents)

    def ollama_mb(self) -> int:
        """Ce qu'Ollama tient maintenant, d'après /api/ps (0 sans Ollama)."""
        return self.llm.resident_mb() if self.llm is not None else 0

    def _note(self, event: str, capability: str, **extra: Any) -> None:
        entry: dict[str, Any] = {
            "t": time.time(),
            "event": event,
            "capability": capability,
            "free_mb": self._mem_free(),
            **extra,
        }
        self.journal.append(entry)
        del self.journal[:-JOURNAL_SIZE]
        detail = "".join(f" {k}={v}" for k, v in extra.items())
        logger.info(
            "gpu_budget: %s %s free=%s%s", event, capability, entry["free_mb"], detail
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
        if loaded:
            # Rafraîchi à chaque synchro : la VRAM d'Ollama bouge sans le bail
            # (garde-fou chargé à côté du modèle servi).
            self._residents["llm"] = self.llm.resident_mb()
        # Un résident « llm » que le modèle servi n'explique plus est retiré,
        # sauf si un bail plus profond le tient encore (Ollama peut ne pas
        # lister un modèle en cours de chargement). À l'entrée de `lease("llm")`
        # le compteur vaut déjà 1 : c'est le nôtre, la vérité d'Ollama prime —
        # sinon le « llm » posé par une modération 7B faisait croire le 27B
        # chargé, rien n'était évincé, et Ollama le posait à moitié sur CPU
        # (20 s par appel, prod 2026-09-20 15:33).
        if not loaded and "llm" in self._residents and self._held.get("llm", 0) <= 1:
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
                self._llm_unloading = True
                freed = True
            else:
                # L'attente « Ollama décharge encore » ne vaut que pour une
                # éviction du LLM : levé par un déchargement passé puis resté
                # tel quel après le retour du 27B, l'indicateur faisait
                # attendre 30 s pleines l'éviction de l'OCR (182 Mo) — S2S à
                # 120 s au lieu de 90, mesuré en prod le 2026-09-24.
                self._llm_unloading = False
                freed = bool(self.engine.release(cap))
                self._note("evict", cap)
            del self._residents[cap]
            return freed
        return None

    def _ollama_still_unloading(self) -> bool:
        """Ollama décharge ses modèles l'un après l'autre, en arrière-plan :
        avec le garde-fou chargé à côté du 27B, le petit est rendu en 2 s et le
        gros n'a pas encore commencé — la règle « plus rien ne bouge » de
        `_settle` concluait à 18 594 Mo orphelins et tuait un brain sain
        (prod, 2026-09-20 14:11). Tant que /api/ps liste un modèle après un
        `unload_llm`, on continue d'attendre (dans la limite d'`evict_wait_s`)."""
        if not self._llm_unloading or self.llm is None:
            return False
        if self.llm.is_loaded():
            return True
        self._llm_unloading = False
        return False

    def orphan_mb(self) -> int:
        """La VRAM que ni les résidents, ni le libre, ni Ollama n'expliquent.
        Ce qu'Ollama déclare tenir (`/api/ps`) n'est jamais orphelin, même
        quand le bail ne le compte plus parmi ses résidents : un déchargement
        en cours, c'est de la VRAM qui revient."""
        held = sum(self._residents.values())
        if "llm" not in self._residents and self.llm is not None:
            held += self.llm.resident_mb()
        return max(0, self.capacity_mb - self._mem_free() - held)

    def _make_room(self, capability: str, need: int) -> None:
        if need > self.ceiling_mb:
            raise GpuBudgetError(
                f"{capability} ({need} Mo) ne tient pas sur ce GPU "
                f"({self.ceiling_mb} Mo planifiables)"
            )
        while self._mem_free() < need:
            free_before = self._mem_free()
            freed = self._evict_oldest(keep=capability)
            if freed is None and self._unload_stray_ollama_models(capability):
                self._settle(capability, need, free_before)
                continue
            if freed is None:
                # Plus aucun résident à évincer et toujours court : la VRAM
                # restante n'appartient à personne (chargement tombé après
                # avoir alloué, mesuré sur le L4 le 2026-09-17 : 20 Go orphelins,
                # le 27B ne revenait plus). Un ramasse-miettes avant de refuser.
                before = self._mem_free()
                self._release_garbage()
                self._note("reclaim", capability, freed_mb=self._mem_free() - before)
                if self._mem_free() >= need:
                    return
                if self._on_wedged is not None:
                    self._note("wedged", capability, orphan_mb=self.orphan_mb())
                    self._on_wedged(capability, need, self._mem_free())
                raise GpuBudgetError(
                    f"{capability} : {need} Mo demandés, {self._mem_free()} libres, "
                    "plus rien à évincer"
                )
            if not freed:
                continue  # fantôme : rien n'était en VRAM, rien à attendre
            self._settle(capability, need, free_before)

    def _unload_stray_ollama_models(self, capability: str) -> bool:
        """Le modèle servi n'est pas chargé (donc « llm » n'est pas résident),
        mais Ollama tient encore d'autres modèles — le garde-fou (1.5B, 7B :
        5 640 Mo mesurés le 2026-09-20). Ils sont déchargés avant de conclure
        qu'il n'y a plus rien à évincer. Vrai si un ordre a été envoyé."""
        if self.llm is None or self._llm_unloading or not self.llm.holds_anything():
            return False
        self.llm.unload()
        self._note("unload_llm", capability, stray=True)
        self._llm_unloading = True
        return True

    def _settle(self, capability: str, need: int, free_before: int) -> None:
        """Attend que la VRAM d'une éviction revienne, sans attendre pour rien.

        La VRAM ne revient pas toujours à l'instant (Ollama décharge en
        arrière-plan, et rend un 27B par morceaux) : on sonde toutes les
        0,5 s tant qu'elle monte, jusqu'au plafond `evict_wait_s`. Mais un
        résident qui ne tenait rien en VRAM (pipeline diffusers déchargé sur
        le CPU, mesuré sur le poste) ne fera jamais monter `mem_free` : dès que
        la valeur n'a pas bougé depuis `settle_s`, on cesse d'attendre et on
        évince le suivant (30 s × 3 perdues sur le poste avant cette règle).
        UNE ligne `wait` par éviction, avec la durée et le gain mesurés.
        """
        start = self._clock()
        deadline = start + self.evict_wait_s
        last_free, last_change = self._mem_free(), start
        while last_free < need and self._clock() < deadline:
            if (
                self._clock() - last_change >= self.settle_s
                and not self._ollama_still_unloading()
            ):
                break  # plus rien ne bouge : cette VRAM ne reviendra pas
            self._sleep(0.5)
            free = self._mem_free()
            if free != last_free:
                last_free, last_change = free, self._clock()
        self._note(
            "wait",
            capability,
            waited_s=round(self._clock() - start, 1),
            freed_mb=last_free - free_before,
        )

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
            fresh = False
            try:
                self._sync_llm()
                if capability in self._residents:
                    self._residents.move_to_end(capability)
                    need = self._need(capability)
                    if capability in self.offloaded and self._mem_free() < need:
                        self._note("reclaim_offloaded", capability)
                        self._make_room(capability, need)
                else:
                    need = self._need(capability)
                    self._make_room(capability, need)
                    self._residents[capability] = need
                    fresh = True
                    if capability == "llm":
                        self._llm_unloading = False  # le 27B revient : fini
                    self._note("load", capability)
            except GpuBudgetError:
                # Échec avant le chargement : rien n'est en VRAM pour elle.
                self._residents.pop(capability, None)
                self._note("error", capability)
                raise
            try:
                yield
            except BaseException:
                if fresh:
                    # Le chargement (ou la première inférence) a échoué : ce que
                    # le chargeur avait déjà posé en VRAM n'est tenu par personne.
                    # Sans ceci, la capacité restait « résidente » avec 0 Mo à
                    # rendre, et l'orphelin bloquait le 27B jusqu'au redémarrage.
                    self._residents.pop(capability, None)
                    before = self._mem_free()
                    self._release_garbage()
                    self._note("error", capability, freed_mb=self._mem_free() - before)
                raise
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


class HostRegistry:
    """Le moteur du bail de processus : tous les hôtes qui tiennent un modèle.

    Références faibles, dans l'ordre d'inscription : un adaptateur jeté sort
    de la liste d'éviction tout seul. `register` est idempotent et bon marché
    (l'accesseur `gpu_budget` l'appelle à chaque lecture).
    """

    def __init__(self) -> None:
        self._hosts: weakref.WeakValueDictionary[int, GpuLeaseMixin] = (
            weakref.WeakValueDictionary()
        )
        # Un autre thread peut lire son premier `gpu_budget` (donc s'inscrire)
        # pendant qu'une éviction parcourt le registre.
        self._lock = threading.Lock()

    def register(self, host: GpuLeaseMixin) -> None:
        with self._lock:
            self._hosts[id(host)] = host

    def hosts(self) -> list[GpuLeaseMixin]:
        """Les hôtes encore vivants, du plus ancien inscrit au plus récent."""
        with self._lock:
            return list(self._hosts.values())

    def release(self, capability: str) -> list[str]:
        """Rend la VRAM d'une capacité chez chaque hôte vivant. Chaque nom est
        préfixé de la classe de l'hôte (`DiffusersAdapter._video_pipe`) pour
        que le journal et `release-models/` disent qui a libéré quoi."""
        freed: list[str] = []
        for host in self.hosts():
            prefix = type(host).__name__
            freed.extend(f"{prefix}.{name}" for name in host.release(capability))
        return freed


def capability_costs(
    model_name: str | None = None, diffusion_model_id: str | None = None
) -> dict[str, int]:
    """Coût VRAM de chaque clé de capacité, lu dans GPU_COSTS_MB avec l'id que
    le chargeur correspondant utilise vraiment (mêmes constantes). Lève
    KeyError si un id n'a pas de ligne : la table se corrige, on ne devine pas
    un coût."""
    # Imports paresseux : ces modules importent `GpuLeaseMixin` d'ici.
    from adapters.inference.audio_mixin import (
        AUDIOLDM_MODEL_ID,
        STT_MODEL_ID,
        XTTS_MODEL_ID,
    )
    from adapters.inference.clip_vision import COLPALI_MODEL_ID, DEFAULT_CLIP_MODEL_NAME
    from adapters.inference.components.manga_ocr_component import MANGA_OCR_MODEL_ID
    from adapters.inference.depth_estimation import DEPTH_MODEL_ID
    from adapters.inference.vlm_mixin import OWLV2_MODEL_ID, SMOLVLM_MODEL_ID
    from core.config import get_config

    return {
        "llm": gpu_cost_mb(model_name or LLM_OLLAMA_MODEL),
        # `vlm` : description d'image (SmolVLM) et détecteur (OwlV2), tous
        # deux chargés en dur par vlm_mixin et résidents sous la même clé :
        # on réserve leur somme. (LOCAL_VLM_MODEL n'est lu que par
        # qwen3_vl_adapter, pas par ce moteur.)
        "vlm": gpu_cost_mb(SMOLVLM_MODEL_ID) + gpu_cost_mb(OWLV2_MODEL_ID),
        "video_vlm": gpu_cost_mb(LOCAL_VIDEO_VLM_MODEL),
        # image_gen_mixin lit `self.model_id` s'il existe, sinon le défaut.
        "flux": gpu_cost_mb(
            diffusion_model_id or LOCAL_DIFFUSION_MODEL_ID, quant=DIFFUSION_QUANT
        ),
        "sdxl_turbo": gpu_cost_mb(LOCAL_VIDEO_DIFFUSION_MODEL),
        "xtts": gpu_cost_mb(XTTS_MODEL_ID),
        "audioldm": gpu_cost_mb(AUDIOLDM_MODEL_ID),
        "stt": gpu_cost_mb(STT_MODEL_ID),
        "ocr": gpu_cost_mb(MANGA_OCR_MODEL_ID),
        "depth": gpu_cost_mb(DEPTH_MODEL_ID),
        "clip": gpu_cost_mb(
            get_config().get("CLIP_MODEL_NAME", DEFAULT_CLIP_MODEL_NAME)
        ),
        "colpali": gpu_cost_mb(COLPALI_MODEL_ID),
        "rerank": gpu_cost_mb(RERANKER_MODEL),
    }


_process_budget: GpuBudget | NoopGpuBudget | None = None
_process_lock = threading.Lock()


def _build_process_budget(
    api_base: str | None, model_name: str | None
) -> GpuBudget | NoopGpuBudget:
    """Construit le bail depuis la VRAM réelle et GPU_COSTS_MB. Ne lève
    jamais : un moteur sans bail vaut mieux qu'un moteur qui ne démarre pas.
    Sans CUDA, silence : c'est le cas nominal des tests et du web CPU."""
    try:
        # Import paresseux : les tests patchent `torch.cuda` avant de
        # construire le moteur, et le web n'a pas besoin de torch ici.
        import torch  # noqa: E402

        if not torch.cuda.is_available():
            return NoopGpuBudget()
        _, total_bytes = torch.cuda.mem_get_info()
    except Exception as e:
        logger.warning("gpu_budget: CUDA insondable, bail désactivé (%s)", e)
        return NoopGpuBudget()
    model = model_name or LLM_OLLAMA_MODEL
    base = api_base or os.getenv("LLM_API_BASE") or "http://localhost:11434/v1"
    try:
        costs = capability_costs(model)
        llm = LlmResident(base, model)
    except KeyError as e:
        # Sous CUDA, un modèle sans ligne dans GPU_COSTS_MB laisse le GPU
        # sans bail : c'est une erreur de table à corriger, pas un détail.
        logger.error("gpu_budget: bail absent, coût VRAM inconnu : %s", e)
        return NoopGpuBudget()
    except Exception as e:
        logger.warning("gpu_budget: bail désactivé (%s)", e)
        return NoopGpuBudget()
    return GpuBudget(
        capacity_mb=total_bytes // 2**20,
        llm=llm,
        engine=HostRegistry(),
        mem_free=lambda: torch.cuda.mem_get_info()[0] // 2**20,
        costs=costs,
        on_wedged=_exit_when_wedged,
    )


WEDGED_EXIT_ORPHAN_MB = int(os.getenv("GPU_BUDGET_WEDGED_EXIT_ORPHAN_MB", "4000"))


def _exit_when_wedged(capability: str, need_mb: int, free_mb: int) -> None:
    """Le processus rend la main quand la VRAM orpheline empêche la capacité
    demandée : Cloud Run relance une instance propre (3 min 30) au lieu de
    laisser un brain qui ne peut plus rien charger répondre 503 à tout jusqu'à
    sa veille (mesuré le 2026-09-19 : 16 Go orphelins, 27B jamais revenu).
    `GPU_BUDGET_WEDGED_EXIT_ORPHAN_MB=0` désactive la sortie (journal seul)."""
    budget = _process_budget
    orphan = budget.orphan_mb() if isinstance(budget, GpuBudget) else 0
    logger.critical(
        "gpu_budget: coincé — %s demande %d Mo, %d libres, %d Mo orphelins",
        capability,
        need_mb,
        free_mb,
        orphan,
    )
    logger.critical("gpu_budget: état CUDA au blocage : %s", cuda_memory_report())
    if WEDGED_EXIT_ORPHAN_MB and orphan >= WEDGED_EXIT_ORPHAN_MB:
        logger.critical("gpu_budget: sortie du processus pour une instance propre")
        logging.shutdown()
        os._exit(3)


def process_budget(
    *, api_base: str | None = None, model_name: str | None = None
) -> GpuBudget | NoopGpuBudget:
    """LE bail du processus, construit une fois (le premier appelant fixe
    l'adresse d'Ollama et le modèle ; les défauts sont ceux de l'env). Ne
    touche jamais Ollama à la construction : seul `lease()` le fait."""
    global _process_budget
    budget = _process_budget
    if budget is not None:
        return budget
    with _process_lock:
        if _process_budget is None:
            _process_budget = _build_process_budget(api_base, model_name)
        return _process_budget


def reset_process_budget() -> None:
    """Pour les tests : le prochain `process_budget()` reconstruit."""
    global _process_budget
    with _process_lock:
        _process_budget = None


def _park_on_cpu(model: Any) -> None:
    """Avant de lâcher un modèle : ses crochets `accelerate` (device_map=auto)
    retirés, ses poids déplacés sur le CPU. Si une référence le retient encore
    (mesuré en prod le 2026-09-19 : 16 Go du VLM vidéo jamais rendus après
    `_video_vlm = None`), la VRAM revient quand même ; la RAM, elle, se
    récupère au ramasse-miettes. Tout est optionnel : un pipeline diffusers
    ou un objet sans `.to` passe sans bruit.

    La VRAM libre est mesurée avant et après : si le déplacement n'a rien
    rendu, la ligne le dit (avertissement) avec le type du modèle et la carte
    des périphériques — en prod le 2026-09-19 (22:39), 17 113 Mo restaient
    orphelins après un déplacement sans erreur, et rien ne disait pourquoi."""
    try:
        from accelerate.hooks import remove_hook_from_module

        remove_hook_from_module(model, recurse=True)
    except Exception:  # noqa: BLE001 - accelerate absent, ou pas un nn.Module
        pass
    try:
        import torch

        if isinstance(model, torch.nn.Module):
            free_before = _cuda_free_mb()
            # Pas `model.to("cpu")` : sur un modèle dispatché par accelerate
            # (`hf_device_map`), transformers le refuse — et l'exception avalée
            # laissait 17 113 Mo orphelins en prod le 2026-09-19 (22:05). Les
            # tenseurs, eux, se déplacent un par un, crochets ou pas.
            moved = 0
            with torch.no_grad():
                for tensor in list(model.parameters()) + list(model.buffers()):
                    if tensor.device.type != "cpu":
                        tensor.data = tensor.data.to("cpu")
                        moved += 1
            if moved:
                _empty_cuda_cache()
                free_after = _cuda_free_mb()
                logger.info(
                    "gpu_budget: %d tenseurs stationnés sur le CPU, VRAM libre %s → %s Mo",
                    moved,
                    free_before,
                    free_after,
                )
                if free_after is not None and free_before is not None:
                    if free_after - free_before < 256:
                        logger.warning(
                            "gpu_budget: stationnement sans effet sur la VRAM "
                            "(%s, device_map=%s) : %s",
                            type(model).__name__,
                            getattr(model, "hf_device_map", None),
                            cuda_memory_report(),
                        )
    except Exception as e:  # noqa: BLE001 - torch absent, tenseur quantisé figé…
        logger.warning("gpu_budget: stationnement CPU incomplet (%s)", e)


def _cuda_free_mb() -> int | None:
    try:
        import torch

        if torch.cuda.is_available():
            return int(torch.cuda.mem_get_info()[0] // (1024 * 1024))
    except Exception:  # noqa: BLE001 - torch absent ou sans CUDA
        pass
    return None


def holders_of(tensors: Iterable[Any]) -> list[tuple[str, int, int]]:
    """Qui retient ces tenseurs : par type de l'objet qui les référence,
    (type, nombre de tenseurs, Mo). Trié du plus lourd au plus léger. Le
    référent immédiat d'un tenseur est souvent un dict (le `__dict__` ou les
    `_parameters` d'un module) : on remonte alors d'un cran, pour nommer le
    module ou l'objet, pas son dictionnaire."""
    import gc

    tally: dict[str, list[int]] = {}
    for tensor in tensors:
        nbytes = int(tensor.untyped_storage().nbytes())
        names: set[str] = set()
        for ref in gc.get_referrers(tensor):
            if isinstance(ref, dict):
                owners = [
                    o
                    for o in gc.get_referrers(ref)
                    if not isinstance(o, (list, dict, tuple))
                ]
                names.update(type(o).__name__ for o in owners)
                if not owners:
                    names.add("dict")
            elif not isinstance(ref, (list, tuple)):
                names.add(type(ref).__name__)
        for name in names or {"(aucun référent)"}:
            count = tally.setdefault(name, [0, 0])
            count[0] += 1
            count[1] += nbytes
    return sorted(
        ((name, n, mb // (1024 * 1024)) for name, (n, mb) in tally.items()),
        key=lambda item: -item[2],
    )


def segments_summary(snapshot: Iterable[dict[str, Any]], limit: int = 8) -> str:
    """Les segments de l'allocateur, du plus gros au plus petit : taille
    réservée et octets encore actifs dedans. Un gros segment presque vide
    mais pas tout à fait est exactement ce que `empty_cache` ne peut rendre."""
    rows = []
    for seg in snapshot:
        active = sum(
            int(b.get("size", 0))
            for b in seg.get("blocks", [])
            if b.get("state") == "active_allocated"
        )
        rows.append((int(seg.get("total_size", 0)), active))
    rows.sort(key=lambda r: -r[0])
    return (
        ", ".join(
            f"{size // (1024 * 1024)} Mo (actif {active // (1024 * 1024)} Mo)"
            for size, active in rows[:limit]
        )
        or "aucun"
    )


def cuda_memory_report(limit: int = 8) -> str:
    """Une ligne qui tranche entre trois causes d'une VRAM qui ne revient pas :
    des tenseurs encore vivants (`allocated` haut, et qui les retient), le
    cache de l'allocateur (`reserved` haut, `allocated` bas) ou de la mémoire
    hors torch (`mem_get_info` seul haut : un autre processus, Ollama)."""
    try:
        import gc

        import torch

        if not torch.cuda.is_available():
            return "cuda absent"
        gc.collect()
        free, total = (v // (1024 * 1024) for v in torch.cuda.mem_get_info())
        allocated = torch.cuda.memory_allocated() // (1024 * 1024)
        reserved = torch.cuda.memory_reserved() // (1024 * 1024)
        live = [
            o for o in gc.get_objects() if isinstance(o, torch.Tensor) and o.is_cuda
        ]
        holders = holders_of(live)[:limit]
        who = ", ".join(f"{name}×{n}={mb} Mo" for name, n, mb in holders) or "aucun"
        return (
            f"libre {free}/{total} Mo, torch allocated {allocated} Mo, "
            f"reserved {reserved} Mo, {len(live)} tenseurs CUDA vivants : {who} ; "
            f"segments : {segments_summary(torch.cuda.memory_snapshot(), limit)}"
        )
    except Exception as e:  # noqa: BLE001 - diagnostic, jamais bloquant
        return f"rapport impossible ({e})"


def _empty_cuda_cache() -> None:
    """Rend au pilote la VRAM que plus aucun tenseur n'occupe.

    Les espaces de travail cuBLAS d'abord : ils sont alloués par l'allocateur
    de torch et gardés à vie du processus, et un segment ne peut être rendu
    tant qu'un seul bloc y reste actif. transformers charge un modèle dans un
    segment unique de sa taille (`caching_allocator_warmup`) ; si l'espace de
    travail y a été taillé, tout le segment reste réservé après le
    stationnement — mesuré en prod le 2026-09-19 (23:18) : 8 Mo alloués,
    15 534 Mo réservés, zéro tenseur CUDA vivant, 17 113 Mo « orphelins »."""
    import gc

    gc.collect()
    try:
        import torch

        if torch.cuda.is_available():
            clear_workspaces = getattr(torch._C, "_cuda_clearCublasWorkspaces", None)
            if clear_workspaces is not None:
                clear_workspaces()
            torch.cuda.empty_cache()
    except Exception:  # torch absent ou sans CUDA : rien a liberer
        pass


class GpuLeaseMixin:
    """`self.gpu_budget` et `release(clé)` pour tout hôte d'un mixin de capacité.

    Le bail est celui du processus (`process_budget`), quel que soit l'hôte :
    `UnifiedInferenceAdapter` comme `DiffusersAdapter`, `AudioTransformersAdapter`
    ou `VisionTransformersAdapter`. Chaque lecture inscrit l'hôte dans le
    registre du bail, pour qu'une éviction sache le trouver. Le setter reste
    (tests, remplacement explicite) et est propre à l'instance.
    """

    # Attributs de modeles charges par les mixins, groupes par clé de capacité
    # du bail VRAM : `release(clé)` remet a None ceux de la clé. Un mixin qui
    # ajoute un modele doit l'ajouter ici, sous sa capacité : cette table est
    # volontairement exhaustive et explicite (pas de reflection sur tous les
    # attributs). `ocr` et `rerank` vivent dans des composants de Unified
    # (`_manga_ocr._pipeline`, `_rerank`) et y sont traites a part.
    MODEL_ATTRS_BY_CAPABILITY: dict[str, tuple[str, ...]] = {
        # VLM image (SmolVLM, vlm_mixin) + détecteur ; le VLM vidéo
        # (video_analysis) est un autre modèle, donc une autre clé.
        "vlm": ("_vlm_model", "_vlm_processor", "_detector_pipeline"),
        "video_vlm": ("_video_vlm", "_video_processor"),
        "flux": ("pipe", "_img2img_pipe", "_inpaint_pipe"),
        "sdxl_turbo": ("_video_pipe",),
        "xtts": ("_tts_model",),
        "audioldm": ("_audioldm_pipeline",),
        "stt": ("_stt_model", "_stt_processor"),
        "depth": ("_depth_pipeline",),
        "clip": ("_clip_model",),
        "colpali": ("_colpali_model", "_colpali_processor"),
    }
    MODEL_ATTRS: tuple[str, ...] = tuple(
        attr for attrs in MODEL_ATTRS_BY_CAPABILITY.values() for attr in attrs
    )

    @property
    def gpu_budget(self) -> GpuBudget | NoopGpuBudget:
        budget = self.__dict__.get("_gpu_budget")
        if budget is None:
            budget = process_budget()
            self._register_with(budget)
        return budget

    @gpu_budget.setter
    def gpu_budget(self, value: GpuBudget | NoopGpuBudget) -> None:
        self.__dict__["_gpu_budget"] = value

    def _register_with(self, budget: GpuBudget | NoopGpuBudget) -> None:
        """S'inscrit comme hôte du bail (no-op sans bail réel)."""
        if isinstance(budget, GpuBudget) and isinstance(budget.engine, HostRegistry):
            budget.engine.register(self)

    def _drop_capability(self, capability: str) -> list[str]:
        """Remet a None les modeles d'UNE capacite, sans vider le cache CUDA
        (l'appelant le fait une fois). Rend les attributs vraiment liberes."""
        freed: list[str] = []
        for attr in self.MODEL_ATTRS_BY_CAPABILITY.get(capability, ()):
            model = getattr(self, attr, None)
            if model is not None:
                _park_on_cpu(model)
                setattr(self, attr, None)
                freed.append(attr)
        return freed

    def release(self, capability: str) -> list[str]:
        """Rend la VRAM d'une capacite (ce que le bail appelle pour evincer un
        resident). Une cle inconnue ne libere rien et ne leve pas : le bail
        n'evince que ce qu'il a vu se charger."""
        freed = self._drop_capability(capability)
        if freed:
            _empty_cuda_cache()
        return freed
