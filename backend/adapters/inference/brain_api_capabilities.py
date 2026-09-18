"""Les capacités NON TEXTUELLES du client Brain : image, vision, vidéo, audio,
3D, manga.

Mixin de `BrainAPIAdapter`. Trente-trois méthodes qui ont toutes la même
forme — construire un corps JSON, appeler `_post` sur une route du brain, en
extraire une clé. Aucune ne décide quoi que ce soit : le transport (`_post`,
ses en-têtes, sa gestion d'erreur, le repli), le streaming, la modération et
la santé restent dans l'adaptateur, qui est le seul à parler HTTP.

`_post` et `_b64` sont fournis par `BrainAPIAdapter`, dont ce mixin est une
part. `_checked_vector` déménage avec le bloc : ses trois seuls appelants sont
ici.
"""

import base64
import logging
from typing import TYPE_CHECKING, Any, Dict, List, Optional

from core.domain.exceptions import InferenceError
from core.ports.inference_port import InferenceNotImplementedError

logger = logging.getLogger("animetix.inference.brain")


class BrainAPICapabilitiesMixin:

    # Déclarés pour que mypy voie le contrat : sans eux, chaque `self._post`
    # est une erreur `attr-defined`. Même motif que les mixins de `fallback`
    # et de `google_genai`.
    #
    # Le stub de `_post` doit rester le MIROIR EXACT de la vraie signature
    # (`BrainAPIAdapter._post`) : c'est lui, et lui seul, que mypy voit depuis
    # ce fichier. Quand `base_url` y a été ajouté sans être répercuté ici, le
    # job `lint` est parti à 50 erreurs sur ce seul module (revue finale,
    # 2026-08-26). Toute nouvelle option de transport se déclare aux DEUX
    # endroits.
    if TYPE_CHECKING:

        vision_api_url: Optional[str]
        heavy_timeout: float

        def _post(
            self,
            path: str,
            body: Dict[str, Any],
            key: Optional[str] = None,
            *,
            what: str,
            base_url: Optional[str] = None,
            timeout: Optional[float] = None,
        ) -> Any: ...

        @staticmethod
        def _b64(data: bytes) -> str: ...

    def generate_image(self, prompt: str, style: str = "") -> str:
        return self._post(
            "/vision/generate",
            {"prompt": prompt, "style": style},
            key="image_url_or_b64",
            what="Image Generation",
            base_url=self.vision_api_url,
            timeout=self.heavy_timeout,
        )

    def generate_sprite(self, prompt: str, style: str = "") -> str:
        """Génère un sprite de personnage via Brain API."""
        sprite_prompt = (
            f"character sprite, full body standing, anime style, {prompt}, "
            f"centered, isolated on pure white background, masterpiece, high quality, "
            f"game asset, concept art"
        )
        try:
            return self.generate_image(sprite_prompt, style)
        except Exception as e:
            logger.error(f"BrainAPI Sprite Generation failed: {e}")
            raise InferenceNotImplementedError(
                f"BrainAPI Sprite Generation failed: {e}"
            ) from e

    @staticmethod
    def _checked_vector(vector: Optional[List[float]], what: str) -> List[float]:
        """Un vecteur absent, vide ou entièrement nul est la même panne
        déguisée -- voir `core.domain.services.visual_index._checked` et
        `adapters.inference.ccip_vision`. Cette classe parle au Brain par
        HTTP : une réponse tronquée, un JSON incomplet ou un modèle qui a
        échoué côté GPU sans lever proprement peuvent tous produire un `[]`
        ou un vecteur nul qui, sans ce garde-fou, partirait tel quel dans la
        recherche et rendrait des voisins arbitraires en ayant l'air valide.
        """
        if not vector or not any(v != 0 for v in vector):
            raise InferenceError(
                f"{what} a rendu un vecteur vide ou nul -- refus de l'utiliser "
                "pour indexer ou chercher : il classerait arbitrairement."
            )
        return vector

    def get_image_embedding(
        self, image_data: bytes, model_id: Optional[str] = None
    ) -> List[float]:
        try:
            vector = self._post(
                "/vision/embedding",
                {"image": self._b64(image_data), "model_id": model_id},
                key="embedding",
                what="Image Embedding",
                base_url=self.vision_api_url,
            )
        except Exception as e:
            raise InferenceError(
                f"BrainAPI image embedding failed (model_id={model_id}): {e}"
            ) from e
        return self._checked_vector(
            vector, f"BrainAPI image embedding (model_id={model_id})"
        )

    def get_text_embedding_clip(self, text: str, model_id: str) -> List[float]:
        """Tour TEXTE du même CLIP -- jamais `get_text_embedding` (l'encodeur de
        phrases générique) : les deux vivent dans des espaces différents."""
        try:
            vector = self._post(
                "/vision/embedding/text",
                {"text": text, "model_id": model_id},
                key="embedding",
                what="CLIP Text Embedding",
                base_url=self.vision_api_url,
            )
        except Exception as e:
            raise InferenceError(
                f"BrainAPI CLIP text embedding failed (model_id={model_id}): {e}"
            ) from e
        return self._checked_vector(
            vector, f"BrainAPI CLIP text embedding (model_id={model_id})"
        )

    def get_character_embedding(self, image_data: bytes) -> List[float]:
        """Embedding CCIP -- « est-ce le MÊME personnage ? ». Pas de `model_id` :
        CCIP est un modèle unique."""
        try:
            vector = self._post(
                "/vision/character/embedding",
                {"image": self._b64(image_data)},
                key="embedding",
                what="CCIP Embedding",
                base_url=self.vision_api_url,
            )
        except Exception as e:
            raise InferenceError(f"BrainAPI CCIP embedding failed: {e}") from e
        return self._checked_vector(vector, "BrainAPI CCIP embedding")

    def classify_image(
        self,
        image_data: bytes,
        candidate_labels: List[str],
        model_id: Optional[str] = None,
    ) -> Dict[str, float]:
        return self._post(
            "/vision/classify",
            {
                "image": self._b64(image_data),
                "candidate_labels": candidate_labels,
                "model_id": model_id,
            },
            key="labels",
            what="Image Classify",
            base_url=self.vision_api_url,
        )

    def detect_objects(
        self,
        image_data: bytes,
        candidate_queries: List[str],
        model_id: Optional[str] = None,
    ) -> List[Dict]:
        return self._post(
            "/vision/detect",
            {
                "image": self._b64(image_data),
                "candidate_labels": candidate_queries,
                "model_id": model_id,
            },
            key="objects",
            what="Object Detection",
            base_url=self.vision_api_url,
            timeout=self.heavy_timeout,
        )

    def get_video_temporal_embeddings(self, video_data: bytes) -> List[Dict[str, Any]]:
        return self._post(
            "/video/embeddings",
            {"video": self._b64(video_data)},
            key="embeddings",
            what="Video Embeddings",
            base_url=self.vision_api_url,
            timeout=self.heavy_timeout,
        )

    def localize_video_actions(
        self, video_data: bytes, action_queries: List[str]
    ) -> List[Dict[str, Any]]:
        return self._post(
            "/video/localize",
            {"video": self._b64(video_data), "queries": action_queries},
            key="actions",
            what="Video Localization",
            base_url=self.vision_api_url,
            timeout=self.heavy_timeout,
        )

    def transform_image_to_anime(
        self, image_data: bytes, studio_style: str, prompt: str = ""
    ) -> str:
        return self._post(
            "/vision/transform/anime",
            {
                "image": self._b64(image_data),
                "studio_style": studio_style,
                "prompt": prompt,
            },
            key="image_url_or_b64",
            what="Image Transform",
            base_url=self.vision_api_url,
            timeout=self.heavy_timeout,
        )

    def transform_video_to_anime(
        self, video_data: bytes, studio_style: str, prompt: str = ""
    ) -> str:
        return self._post(
            "/video/transform/anime",
            {
                "video": self._b64(video_data),
                "studio_style": studio_style,
                "prompt": prompt,
            },
            key="video_url_or_b64",
            what="Video Transform",
            base_url=self.vision_api_url,
            timeout=self.heavy_timeout,
        )

    def generate_soundscape(
        self, video_metadata: Dict[str, Any], prompt: Optional[str] = None
    ) -> str:
        return self._post(
            "/audio/generate/soundscape",
            {"video_metadata": video_metadata, "prompt": prompt},
            key="audio_url_or_b64",
            what="Soundscape",
            base_url=self.vision_api_url,
            timeout=self.heavy_timeout,
        )

    def clone_voice(
        self, text: str, reference_audio: bytes, language: str = "fr"
    ) -> bytes:
        audio_b64 = self._post(
            "/audio/clone-voice",
            {
                "text": text,
                "reference_audio": self._b64(reference_audio),
                "language": language,
            },
            key="audio_b64",
            what="Voice Cloning",
            base_url=self.vision_api_url,
            timeout=self.heavy_timeout,
        )
        return base64.b64decode(audio_b64)

    def speech_to_speech(self, audio_input: bytes, system_prompt: str = "") -> bytes:
        audio_b64 = self._post(
            "/audio/speech-to-speech",
            {"audio": self._b64(audio_input), "system_prompt": system_prompt},
            key="audio_b64",
            what="Speech-to-Speech",
            base_url=self.vision_api_url,
            timeout=self.heavy_timeout,
        )
        return base64.b64decode(audio_b64)

    def estimate_depth(self, image_data: bytes) -> bytes:
        depth_b64 = self._post(
            "/vision/depth",
            {"image": self._b64(image_data)},
            key="depth_b64",
            what="Depth Estimation",
            base_url=self.vision_api_url,
            timeout=self.heavy_timeout,
        )
        return base64.b64decode(depth_b64)

    def generate_3d_scene(
        self, image_data: bytes, depth_map: bytes, mode: str = "gaussian_splatting"
    ) -> Dict[str, Any]:
        return self._post(
            "/vision/generate-3d",
            {"image": self._b64(image_data), "depth_map": self._b64(depth_map)},
            key="scene_data",
            what="3D Generation",
            base_url=self.vision_api_url,
            timeout=self.heavy_timeout,
        )

    def process_manga_page(self, image_data: bytes) -> Dict[str, Any]:
        return self._post(
            "/vision/manga/process",
            {"image": self._b64(image_data)},
            what="Manga Processing",
            base_url=self.vision_api_url,
            timeout=self.heavy_timeout,
        )

    def translate_manga_page(
        self, image_data: bytes, target_lang: str = "Français"
    ) -> Dict[str, Any]:
        return self._post(
            "/vision/manga/translate",
            {"image": self._b64(image_data), "target_lang": target_lang},
            what="Manga Translation",
            base_url=self.vision_api_url,
            timeout=self.heavy_timeout,
        )

    def inpaint_text_bubbles(
        self, image_data: bytes, text_placements: List[Dict]
    ) -> str:
        return self._post(
            "/vision/manga/inpaint",
            {"image": self._b64(image_data), "text_placements": text_placements},
            key="image_url_or_b64",
            what="Manga In-painting",
            base_url=self.vision_api_url,
            timeout=self.heavy_timeout,
        )

    def generate_image_description(
        self,
        image_data: bytes,
        prompt: str = "Décris cette image d'anime de manière très détaillée.",
    ) -> str:
        return self._post(
            "/vision/describe",
            {"image": self._b64(image_data), "prompt": prompt},
            key="description",
            what="Image Description",
            base_url=self.vision_api_url,
            timeout=self.heavy_timeout,
        )

    def generate_video_description(
        self,
        video_data: bytes,
        prompt: str = "Décris cette vidéo d'anime de manière très détaillée.",
    ) -> str:
        return self._post(
            "/video/describe",
            {"video": self._b64(video_data), "prompt": prompt},
            key="description",
            what="Video Description",
            base_url=self.vision_api_url,
            timeout=self.heavy_timeout,
        )

    def rerank_documents(self, query: str, documents: List[str]) -> List[float]:
        return self._post(
            "/v1/rerank",
            {"query": query, "documents": documents},
            key="scores",
            what="Document Rerank",
            base_url=self.vision_api_url,
        )

    def get_diagnostics(self, prompt: str, completion: str) -> Dict[str, Any]:
        return self._post(
            "/diagnostics",
            {"prompt": prompt, "completion": completion},
            key="diagnostics",
            what="Diagnostics",
            base_url=self.vision_api_url,
        )

    def calculate_uncertainty(self, prompt: str, completion: str) -> Dict[str, float]:
        return self._post(
            "/uncertainty",
            {"prompt": prompt, "completion": completion},
            key="uncertainty_metrics",
            what="Uncertainty",
            base_url=self.vision_api_url,
        )

    def visual_rerank(
        self, query: str, image_urls: List[str], system_prompt: str = ""
    ) -> List[Dict[str, Any]]:
        return self._post(
            "/vision/rerank",
            {
                "query": query,
                "image_urls": image_urls,
                "system_prompt": system_prompt,
            },
            key="reranked_items",
            what="Visual Rerank",
            base_url=self.vision_api_url,
        )

    def get_multimodal_late_interaction(self, image_data: bytes) -> List[List[float]]:
        return self._post(
            "/vision/late-interaction",
            {"image": self._b64(image_data)},
            key="embeddings",
            what="Late Interaction",
            base_url=self.vision_api_url,
            timeout=self.heavy_timeout,
        )
