"""VLM (Visual Language Model) and Object Detection mixin for Inference adapters."""

import logging  # noqa: E402
from typing import TYPE_CHECKING, Dict, List, Optional  # noqa: E402

from adapters.inference.gpu_budget import GpuLeaseMixin  # noqa: E402
from core.domain.exceptions import InferenceError  # noqa: E402
from core.utils.lazy_import import lazy_import  # noqa: E402
from core.utils.model_registry import (  # noqa: E402
    resolve_trust_remote_code,
    trusted_revision,
)

torch = lazy_import("torch")
transformers = lazy_import("transformers")
pipeline = lazy_import("transformers.pipeline")

logger = logging.getLogger("animetix.inference.vlm_mixin")

# Ids chargés en dur ici, aussi clés de GPU_COSTS_MB pour le bail VRAM
# (capacité `vlm` = description d'image + détecteur).
SMOLVLM_MODEL_ID = "HuggingFaceTB/SmolVLM-Instruct"
OWLV2_MODEL_ID = "google/owlv2-base-patch16-ensemble"


class VlmMixin(GpuLeaseMixin):
    """Provides local VLM description and object detection capabilities."""

    if TYPE_CHECKING:

        def _log_usage(
            self,
            engine: str,
            input_tokens: int = 0,
            output_tokens: int = 0,
            units: int = 0,
            allocated_budget: int = 0,
        ) -> None: ...

    def detect_objects(
        self,
        image_data: bytes,
        candidate_queries: List[str],
        model_id: Optional[str] = None,
    ) -> List[Dict]:
        """Détecte des objets via OwlViT."""
        # Bail VRAM `vlm` : chargement et passe avant sous le même bail. Le
        # `with` enveloppe le `try` : un refus du bail (GpuBudgetError) doit
        # remonter tel quel, pas ré-enveloppé en InferenceError (c'est un 503
        # « GPU occupé » côté brain, pas un 500).
        with self.gpu_budget.lease("vlm"):
            try:
                from io import BytesIO  # noqa: E402

                from PIL import Image  # noqa: E402
                from transformers import pipeline  # noqa: E402

                img = Image.open(BytesIO(image_data)).convert("RGB")
                detector_id = model_id or OWLV2_MODEL_ID

                if getattr(self, "_detector_pipeline", None) is None:
                    logger.info(f"🏗️ Loading Object Detector: {detector_id}")
                    self._detector_pipeline = pipeline(
                        "zero-shot-object-detection",
                        model=detector_id,
                        device=0 if torch.cuda.is_available() else -1,
                    )

                results = self._detector_pipeline(
                    img, candidate_labels=candidate_queries, threshold=0.05
                )
                self._log_usage(engine=f"transformers:{detector_id}", units=1)

                return [
                    {
                        "label": res["label"],
                        "score": res["score"],
                        "box": [
                            res["box"]["xmin"],
                            res["box"]["ymin"],
                            res["box"]["xmax"],
                            res["box"]["ymax"],
                        ],
                    }
                    for res in results
                ]
            except Exception as e:
                # LEVER, et non rendre `[]`.
                #
                # `[]` est rangé dans `DEFAULT_WHEN_EXHAUSTED` de `result_policy`
                # parce que « aucun objet trouvé » est une réponse légitime. Le
                # rendre ICI rendait une PANNE indistinguable de ce constat : la
                # chaîne de repli s'arrêtait sur ce premier « succès » et ne
                # consultait ni le brain ni Gemini. Une image corrompue, un
                # modèle absent ou un OOM ressortaient donc en « cette image ne
                # contient rien de ce que vous cherchez ».
                #
                # Seul l'adaptateur sait distinguer les deux, donc c'est ici que
                # la distinction doit être faite. `GoogleGenAIVision` lève déjà ;
                # les endpoints du brain sont enveloppés de `@handle_brain_errors`,
                # qui traduit l'exception en 500 — que le client relit comme un
                # échec, donc la chaîne bascule.
                logger.error(f"❌ Local Object Detection failed: {e}")
                raise InferenceError(f"Local object detection failed: {e}") from e

    def generate_image_description(
        self, image_data: bytes, prompt: str = "Décris cette image d'anime."
    ) -> str:
        """Génère une description d'image via SmolVLM."""
        # Bail VRAM `vlm` : chargement et génération sous le même bail ; le
        # `with` enveloppe le `try` pour qu'un refus du bail remonte tel quel.
        with self.gpu_budget.lease("vlm"):
            try:
                from io import BytesIO  # noqa: E402

                from PIL import Image  # noqa: E402
                from transformers import (
                    AutoModelForVision2Seq,  # noqa: E402
                    AutoProcessor,
                )

                img = Image.open(BytesIO(image_data)).convert("RGB")
                vlm_id = SMOLVLM_MODEL_ID

                if getattr(self, "_vlm_model", None) is None:
                    logger.info(f"🏗️ Loading Local VLM: {vlm_id}")
                    self._vlm_processor = AutoProcessor.from_pretrained(
                        vlm_id, revision=trusted_revision(vlm_id) or "main"
                    )
                    self._vlm_model = AutoModelForVision2Seq.from_pretrained(
                        vlm_id,
                        revision=trusted_revision(vlm_id) or "main",
                        trust_remote_code=resolve_trust_remote_code(vlm_id),
                        torch_dtype=(
                            torch.bfloat16
                            if torch.cuda.is_available()
                            else torch.float32
                        ),
                    ).to("cuda" if torch.cuda.is_available() else "cpu")

                messages = [
                    {
                        "role": "user",
                        "content": [
                            {"type": "image"},
                            {"type": "text", "text": prompt},
                        ],
                    }
                ]

                text = self._vlm_processor.apply_chat_template(
                    messages, add_generation_prompt=True
                )
                inputs = self._vlm_processor(
                    text=text, images=[img], return_tensors="pt"
                ).to(self._vlm_model.device)

                generated_ids = self._vlm_model.generate(**inputs, max_new_tokens=512)
                res = self._vlm_processor.batch_decode(
                    generated_ids, skip_special_tokens=True
                )[0]

                if "Assistant:" in res:
                    res = res.split("Assistant:")[-1].strip()

                self._log_usage(engine=f"transformers:{vlm_id}", units=1)
                return res
            except Exception as e:
                # LEVER, et non rendre « Échec description locale. ».
                #
                # `result_policy` range `generate_image_description` dans
                # `EMPTY_IS_FAILURE` — « un vide ici est une panne déguisée » —
                # mais `is_empty` mesure la TAILLE, volontairement, pour ne pas
                # confondre `0.0` ou `False` avec une absence. Ce message fait
                # 25 caractères : la politique le lisait comme un SUCCÈS, la
                # chaîne s'arrêtait, et le texte d'erreur partait dans ce qui
                # consomme des descriptions.
                logger.error(f"❌ Local Image description failed: {e}")
                raise InferenceError(f"Local image description failed: {e}") from e
