from dataclasses import dataclass, field
from typing import Any, Callable, Optional

from adapters.inference.gpu_budget import GpuBudget, NoopGpuBudget


@dataclass
class InferenceComponentContext:
    """Cross-cutting collaborators a composed inference component needs.

    Built by the host adapter from its own ``_log_usage`` and ``generate``.
    ``gpu_budget`` est le bail VRAM (gpu_budget.py) que les composants tiennent
    autour du chargement et de l'inférence : `UnifiedInferenceAdapter` y passe
    le sien ; les autres hôtes gardent le no-op, un par contexte (son journal
    est mutable, il ne se partage pas).
    """

    log_usage: Callable[..., None]
    generate: Optional[Callable[..., Any]] = None
    gpu_budget: GpuBudget | NoopGpuBudget = field(default_factory=NoopGpuBudget)
