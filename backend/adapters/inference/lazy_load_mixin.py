import logging
from typing import Any, Callable, Literal

from adapters.inference.gpu_budget import GpuLeaseMixin
from core.domain.exceptions import InferenceError

logger = logging.getLogger("animetix.inference.lazy_load")


class LazyLoadMixin(GpuLeaseMixin):
    """Idempotent best-effort lazy-load helper for adapters/mixins that load
    several sub-models on demand (each into its own attribute).

    ``_lazy_load`` is a no-op when ``attr`` is already truthy; otherwise it runs
    ``loader`` (which sets ``self.<attr>``). On failure it logs and, by policy,
    either swallows (default) or wraps the error in ``InferenceError``.
    """

    _lazy_loaded: set[
        str
    ]  # attributs charges par _lazy_load, a liberer par release_models

    def _lazy_load(
        self,
        attr: str,
        loader: Callable[[], Any],
        *,
        label: str,
        on_error: Literal["swallow", "raise"] = "swallow",
    ) -> None:
        if getattr(self, attr, None):
            return
        try:
            loader()
        except Exception as e:
            logger.error(f"❌ Failed to load {label}: {e}")
            if on_error == "raise":
                raise InferenceError(
                    f"Critical failure during {label} model loading: {e}"
                ) from e
        else:
            self._remember_loaded(attr)

    def _remember_loaded(self, attr: str) -> None:
        if not hasattr(self, "_lazy_loaded"):
            self._lazy_loaded = set()
        self._lazy_loaded.add(attr)

    def release_models(self) -> list[str]:
        """Remet a None chaque attribut charge par `_lazy_load`, libere le cache
        CUDA, et rend la liste des attributs liberes (vide si rien n'etait charge).
        Idempotent."""
        freed: list[str] = []
        for attr in sorted(getattr(self, "_lazy_loaded", set())):
            if getattr(self, attr, None) is not None:
                setattr(self, attr, None)
                freed.append(attr)
        _empty_cuda_cache()
        return freed


def _empty_cuda_cache() -> None:
    import gc

    gc.collect()
    try:
        import torch

        if torch.cuda.is_available():
            torch.cuda.empty_cache()
    except Exception:  # torch absent ou sans CUDA : rien a liberer
        pass
