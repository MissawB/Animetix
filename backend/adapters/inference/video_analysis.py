"""Video analysis mixin for VisionTransformersAdapter."""

import logging  # noqa: E402
from typing import TYPE_CHECKING, Any, Dict, List  # noqa: E402

from adapters.inference.gpu_budget import GpuBudgetError, GpuLeaseMixin  # noqa: E402
from core.domain.exceptions import InferenceError  # noqa: E402
from core.utils.lazy_import import lazy_import  # noqa: E402
from core.utils.model_registry import (  # noqa: E402
    resolve_trust_remote_code,
    trusted_revision,
)

torch = lazy_import("torch")
transformers = lazy_import("transformers")

logger = logging.getLogger("animetix.inference.video_analysis")


class VideoAnalysisMixin(GpuLeaseMixin):
    """Provides video temporal analysis, action localization, and description."""

    if TYPE_CHECKING:

        def _log_usage(
            self,
            engine: str,
            input_tokens: int = 0,
            output_tokens: int = 0,
            units: int = 0,
            allocated_budget: int = 0,
        ) -> None: ...

    def _load_video_vlm(self):
        """Chargement paresseux de Qwen3-VL pour le RAG temporel."""
        if getattr(self, "_video_vlm", None) is not None:
            return
        try:
            import torch as _torch  # noqa: E402

            # AutoModelForImageTextToText et non Qwen2VLForConditionalGeneration :
            # le défaut est un Qwen3-VL, et la classe Qwen2-VL le charge en
            # « size mismatch for bias ([1152] vs [1280]) » -- mesuré sur le L4 le
            # 2026-09-12, invisible sur le poste où le substitut est un Qwen2-VL.
            from transformers import (
                AutoModelForImageTextToText,  # noqa: E402
                AutoProcessor,
                BitsAndBytesConfig,
            )

            logger.info("📽️ Loading the video VLM for Temporal RAG...")
            from core.utils.local_models import LOCAL_VIDEO_VLM_MODEL  # noqa: E402

            model_id = LOCAL_VIDEO_VLM_MODEL

            quantization_config = None
            if getattr(self, "use_4bit", False):
                quantization_config = BitsAndBytesConfig(
                    load_in_4bit=True,
                    bnb_4bit_compute_dtype=_torch.float16,
                    bnb_4bit_use_double_quant=True,
                    bnb_4bit_quant_type="nf4",
                )

            self._video_processor = AutoProcessor.from_pretrained(
                model_id, revision=trusted_revision(model_id) or "main"
            )
            self._video_vlm = AutoModelForImageTextToText.from_pretrained(
                model_id,
                revision=trusted_revision(model_id) or "main",
                torch_dtype=(
                    _torch.float16 if _torch.cuda.is_available() else _torch.float32
                ),
                device_map="auto",
                quantization_config=quantization_config,
                trust_remote_code=resolve_trust_remote_code(model_id),
            )
        except Exception as e:
            logger.error(f"❌ Failed to load Qwen3-VL: {e}")
            raise InferenceError(f"Video VLM loading failed: {str(e)}") from e

    def _sample_video_frames(self, video_data: bytes, max_frames: int = 8) -> List:
        """Helper pour extraire des frames uniformément d'un buffer vidéo."""
        try:
            import os  # noqa: E402
            import tempfile  # noqa: E402

            import imageio  # noqa: E402
            from PIL import Image  # noqa: E402

            with tempfile.NamedTemporaryFile(delete=False, suffix=".mp4") as tmp:
                tmp.write(video_data)
                tmp_path = tmp.name

            reader = imageio.get_reader(tmp_path)
            meta = reader.get_meta_data()
            fps = meta.get("fps", 24)
            duration = meta.get("duration", 0)

            total_frames = int(duration * fps)
            indices = [int(i * total_frames / max_frames) for i in range(max_frames)]

            frames = []
            for i, frame in enumerate(reader):
                if i in indices:
                    frames.append(Image.fromarray(frame).convert("RGB"))
                if len(frames) >= max_frames:
                    break

            reader.close()
            os.unlink(tmp_path)
            return frames
        except Exception as e:
            logger.error(f"❌ Frame sampling failed: {e}")
            return []

    def get_video_temporal_embeddings(self, video_data: bytes) -> List[Dict[str, Any]]:
        """Analyse temporelle profonde via Qwen3-VL."""
        # Bail VRAM `video_vlm` : chargement et génération sous le même bail,
        # refermé avant celui de CLIP plus bas (jamais emboîtés : le GPU n'a
        # pas à tenir les deux modèles pour un seul appel). Le `with` enveloppe
        # le `try` : un refus du bail remonte tel quel (503), pas en 500.
        with self.gpu_budget.lease("video_vlm"):
            try:
                self._load_video_vlm()
                frames = self._sample_video_frames(video_data, max_frames=8)
                if not frames:
                    return []

                messages = [
                    {
                        "role": "user",
                        "content": [
                            {"type": "video", "video": frames, "fps": 1.0},
                            {
                                "type": "text",
                                "text": "Describe the main actions and key moments in this video segment with timestamps.",
                            },
                        ],
                    }
                ]

                text = self._video_processor.apply_chat_template(
                    messages, tokenize=False, add_generation_prompt=True
                )
                inputs = self._video_processor(
                    text=[text], videos=[frames], padding=True, return_tensors="pt"
                ).to(self._video_vlm.device)

                generated_ids = self._video_vlm.generate(**inputs, max_new_tokens=256)
                output_text = self._video_processor.batch_decode(
                    generated_ids,
                    skip_special_tokens=True,
                    clean_up_tokenization_spaces=False,
                )[0]
            except Exception as e:
                logger.error(f"❌ Video temporal analysis failed: {e}")
                raise InferenceError(f"Video reasoning failed: {str(e)}") from e

        self._log_usage(engine="transformers:Qwen3-VL-8B:temporal", units=1)

        # --- Extract Text Embedding for RAG ---
        embedding = []
        try:
            # Assuming this mixin is used in an adapter that also has ClipVisionMixin
            if hasattr(self, "_load_clip_model"):
                with self.gpu_budget.lease("clip"):
                    self._load_clip_model()
                    clip_model = getattr(self, "_clip_model", None)
                    if clip_model is not None:
                        embedding = clip_model.encode(output_text).tolist()
        except GpuBudgetError:
            raise  # un GPU qui ne peut pas servir n'est pas un embedding vide
        except Exception as e:
            logger.warning(f"Could not generate embedding for video summary: {e}")

        return [
            {
                "start": 0,
                "end": -1,
                "summary": output_text,
                "confidence": 0.9,
                "embedding": embedding,
            }
        ]

    def localize_video_actions(
        self, video_data: bytes, action_queries: List[str]
    ) -> List[Dict[str, Any]]:
        """Localise des actions spécifiques dans une vidéo via raisonnement par fenêtre glissante."""
        # Bail VRAM `video_vlm` : un seul bail pour le chargement et toutes
        # les requêtes (le relâcher entre deux laisserait un autre modèle
        # s'intercaler et forcerait un rechargement). Le `with` enveloppe le
        # `try` : un refus du bail remonte tel quel (503), pas en 500.
        with self.gpu_budget.lease("video_vlm"):
            try:
                import orjson  # noqa: E402

                self._load_video_vlm()
                frames = self._sample_video_frames(video_data, max_frames=8)
                if not frames:
                    return []

                all_found_actions = []

                for query in action_queries:
                    prompt = (
                        f"Analyze this video and find the exact timestamps where the action '{query}' occurs. "
                        "Return ONLY a JSON list of objects with 'start' (seconds), 'end' (seconds), and 'confidence' (0-1). "
                        "Example: [{'start': 1.5, 'end': 3.2, 'confidence': 0.85}]. If not found, return []."
                    )

                    messages = [
                        {
                            "role": "user",
                            "content": [
                                {"type": "video", "video": frames, "fps": 1.0},
                                {"type": "text", "text": prompt},
                            ],
                        }
                    ]

                    text = self._video_processor.apply_chat_template(
                        messages, tokenize=False, add_generation_prompt=True
                    )
                    inputs = self._video_processor(
                        text=[text],
                        videos=[frames],
                        padding=True,
                        return_tensors="pt",
                    ).to(self._video_vlm.device)

                    generated_ids = self._video_vlm.generate(
                        **inputs, max_new_tokens=128
                    )
                    response = self._video_processor.batch_decode(
                        generated_ids,
                        skip_special_tokens=True,
                        clean_up_tokenization_spaces=False,
                    )[0]

                    self._log_usage(engine="transformers:Qwen3-VL-8B:localize", units=1)

                    try:
                        if "[" in response and "]" in response:
                            json_str = response[
                                response.find("[") : response.rfind("]") + 1
                            ]
                            localizations = orjson.loads(json_str)
                            for loc in localizations:
                                loc["action"] = query
                                all_found_actions.append(loc)
                    except Exception as e:
                        logger.warning(
                            f"Failed to parse VLM localization for '{query}': {e}"
                        )

                return all_found_actions

            except Exception as e:
                logger.error(f"❌ Action localization failed: {e}")
                raise InferenceError(
                    f"Video action localization failed: {str(e)}"
                ) from e

    def generate_video_description(
        self, video_data: bytes, prompt: str = "Décris cette vidéo d'anime."
    ) -> str:
        """Utilise Qwen3-VL pour décrire une vidéo."""
        # Bail VRAM `video_vlm` : chargement et génération sous le même bail.
        # Le `with` enveloppe le `try`, et un refus du bail n'est jamais
        # dégradé en texte d'erreur : c'est un 503, pas une description.
        with self.gpu_budget.lease("video_vlm"):
            try:
                self._load_video_vlm()
                frames = self._sample_video_frames(video_data, max_frames=8)
                if not frames:
                    return "Aucune frame extraite."

                messages = [
                    {
                        "role": "user",
                        "content": [
                            {"type": "video", "video": frames, "fps": 1.0},
                            {"type": "text", "text": prompt},
                        ],
                    }
                ]

                text = self._video_processor.apply_chat_template(
                    messages, tokenize=False, add_generation_prompt=True
                )
                inputs = self._video_processor(
                    text=[text], videos=[frames], padding=True, return_tensors="pt"
                ).to(self._video_vlm.device)

                generated_ids = self._video_vlm.generate(**inputs, max_new_tokens=512)
                output_text = self._video_processor.batch_decode(
                    generated_ids,
                    skip_special_tokens=True,
                    clean_up_tokenization_spaces=False,
                )[0]

                self._log_usage(
                    engine="transformers:Qwen3-VL-8B:video_description", units=1
                )

                return output_text
            except GpuBudgetError:
                raise
            except InferenceError:
                raise
            except Exception as e:
                # Une erreur n'est pas une description : rendre « Erreur … » en
                # 200 faisait passer un VLM jamais chargé pour un VLM qui décrit
                # (mesuré sur le L4 : 226 caractères d'erreur servis comme texte).
                logger.error(f"❌ Video description failed: {e}")
                raise InferenceError(f"Video description failed: {e}") from e
