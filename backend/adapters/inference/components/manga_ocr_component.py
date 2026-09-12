import logging
import os
from io import BytesIO
from typing import Any, Dict

from adapters.inference.components.context import InferenceComponentContext
from adapters.inference.gpu_budget import GpuBudgetError
from core.utils.lazy_import import lazy_import

torch = lazy_import("torch")
transformers = lazy_import("transformers")

logger = logging.getLogger("animetix.inference.manga_ocr_component")

# Clé de GPU_COSTS_MB lue par le bail VRAM (capacité `ocr`).
MANGA_OCR_MODEL_ID = "microsoft/trocr-base-handwritten"


class MangaOcrComponent:
    """Manga page OCR / text extraction, composable.

    Logic copied verbatim from MangaOcrMixin; ``self._log_usage`` is replaced by
    the injected context and the lazy pipeline cache lives on the component.
    """

    def __init__(self, ctx: InferenceComponentContext):
        self._ctx = ctx
        self._pipeline: Any = None

    def process_manga_page(self, image_data: bytes) -> Dict[str, Any]:
        # Bail VRAM `ocr` : chargement et lecture sous le même bail. Le `with`
        # enveloppe le `try`, et un refus du bail n'est jamais dégradé en
        # `status: error` : c'est un 503, pas une page sans texte.
        with self._ctx.gpu_budget.lease("ocr"):
            try:
                from PIL import Image  # noqa: E402

                img = Image.open(BytesIO(image_data)).convert("RGB")

                model_id = MANGA_OCR_MODEL_ID
                if self._pipeline is None:
                    logger.info(
                        "🏗️ Loading Manga OCR (fallback to generic OCR if specialized unavailable)..."
                    )
                    mount_path = os.getenv("GCP_MODELS_MOUNT_PATH", "/mnt/models")
                    local_model_path = os.path.join(mount_path, "manga-ocr")
                    if os.path.exists(local_model_path):
                        logger.info(
                            f"📚 Loading Manga OCR from local FUSE path: {local_model_path}"
                        )
                        model_id = local_model_path

                    self._pipeline = transformers.pipeline(
                        "image-to-text",
                        model=model_id,
                        device=0 if torch.cuda.is_available() else -1,
                    )

                result = self._pipeline(img)
                extracted_text = result[0]["generated_text"] if result else ""

                self._ctx.log_usage(engine=f"transformers:{model_id}:ocr", units=1)

                # TrOCR rend du texte, pas de mise en page. Jusqu'au 2026-09-12
                # le composant INVENTAIT deux boîtes aux positions arbitraires
                # (texte coupé à 50 caractères), sous la clé `box` que personne
                # ne lisait : les traducteurs cherchent `bbox` et tombaient
                # donc, par accident, sur leur branche pleine page. Layout vide
                # = même résultat, mais voulu et dit ; un vrai détecteur de
                # bulles remplira cette liste avec `bbox`, la clé que
                # `inpaint_text_bubbles` attend.
                return {
                    "text": extracted_text,
                    "layout": [],
                    "status": "success",
                }
            except GpuBudgetError:
                raise
            except Exception as e:
                logger.error(f"❌ Manga OCR failed: {e}")
                return {
                    "text": "",
                    "layout": [],
                    "status": "error",
                    "message": str(e),
                }
