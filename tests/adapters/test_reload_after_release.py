"""`release_models()` (Task 1) remet les attributs de modeles a `None`, mais
plusieurs mixins decident de (re)charger avec `hasattr(self, "_x")` : apres
une liberation, l'attribut EXISTE toujours (valeur `None`), le rechargement
est saute, et l'appel plante.

Mesure sur la sonde locale : `Depth estimation failed: 'NoneType' object is
not callable` juste apres un `release_models()`.
"""

import io
from unittest.mock import MagicMock, patch

from adapters.inference.unified_inference_adapter import UnifiedInferenceAdapter
from PIL import Image

DEPTH_PIPELINE = "adapters.inference.depth_estimation.pipeline"


def _png_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (4, 4)).save(buf, format="PNG")
    return buf.getvalue()


def test_depth_estimation_reloads_after_release_models(monkeypatch):
    monkeypatch.setenv("LLM_API_URL", "http://localhost:11434/v1")
    engine = UnifiedInferenceAdapter(
        api_base="http://localhost:11434/v1", model_name="x"
    )

    loaded_pipeline = MagicMock(return_value={"depth": Image.new("L", (4, 4))})
    loader = MagicMock(return_value=loaded_pipeline)

    with patch(DEPTH_PIPELINE, loader):
        engine.estimate_depth(_png_bytes())
        assert loader.call_count == 1

        engine.release_models()

        # Apres liberation, l'attribut existe (None) : le rechargement doit
        # avoir lieu, pas planter sur `'NoneType' object is not callable`.
        engine.estimate_depth(_png_bytes())
        assert loader.call_count == 2
