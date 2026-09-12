"""Bail VRAM : le L4 en temps partagé entre le LLM résident et les gros modèles.

Voir docs/specs/2026-09-12-gpu-lease-design.md. Une seule règle : un modèle ne
se charge que si la table des coûts dit qu'il tient ; sinon le bail évince,
du plus ancien au plus récent, mixins puis LLM, et attend que la VRAM soit là.
"""

from __future__ import annotations

import logging
from typing import Any, Callable

from core.domain.exceptions import InferenceError
from core.utils.local_models import gpu_cost_mb
from core.utils.security import safe_http_request

logger = logging.getLogger("animetix.inference.gpu_budget")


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
        """keep_alive à 0 : Ollama libère la VRAM du modèle sans l'oublier."""
        self._request(
            "POST",
            f"{self.native}/api/generate",
            json={"model": self.model_name, "keep_alive": 0},
            timeout=30,
            allow_internal=True,
        )
