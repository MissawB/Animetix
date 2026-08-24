"""Délégation des capacités d'`InferencePort` à la chaîne de repli.

Mixin de `FallbackInferenceAdapter` — chacune de ces méthodes ne fait
qu'exposer une capacité du port en la faisant passer par `_fallback_call`,
qui porte, lui, toute la logique de routage et de repli. Aucune décision
n'est prise ici : c'est la surface, pas la mécanique.

Deux méthodes dérogent, et pour une raison locale : `calculate_uncertainty`
répond depuis le cache de logprobs de la dernière génération quand il
correspond, et `calculate_visual_similarity` contraint le résultat en
`float`. Le reste est de la délégation d'une ligne.

`_fallback_call`, `_last_completion` et `_last_logprobs` sont fournis par
`FallbackInferenceAdapter`, dont ce mixin est une part.
"""

import logging
from typing import TYPE_CHECKING, Any, Dict, List, Optional

from core.domain.entities.ai_schemas import TokenLogProb

# Même logger que l'adaptateur : un `patch(".../fallback_adapter.logger...")`
# mute un attribut sur cet objet partagé, il continue donc de mordre ici.
logger = logging.getLogger("animetix.inference.fallback")


class FallbackCapabilityDelegationMixin:

    # Déclarés pour que mypy voie le contrat : sans eux, chaque
    # `self._fallback_call` est une erreur `attr-defined`. Même motif que
    # `GoogleGenAIVisionMixin`.
    if TYPE_CHECKING:
        _last_completion: Optional[str]
        _last_logprobs: Optional[List[TokenLogProb]]

        def _fallback_call(self, method_name: str, *args: Any) -> Any: ...

    # --- Text Modality ---
    def get_text_embedding(self, text: str) -> List[float]:
        return self._fallback_call("get_text_embedding", text)

    def moderate_content(self, text: str, categories: List[str]) -> Dict[str, Any]:
        return self._fallback_call("moderate_content", text, categories)

    def get_diagnostics(self, prompt: str, completion: str) -> Dict[str, Any]:
        return self._fallback_call("get_diagnostics", prompt, completion)

    def calculate_uncertainty(self, prompt: str, completion: str) -> Dict[str, float]:
        if self._last_completion == completion and self._last_logprobs:
            logprobs = [
                lp.logprob for lp in self._last_logprobs if lp.logprob is not None
            ]
            if logprobs:
                import numpy as np  # noqa: E402

                avg_entropy = -sum(logprobs) / len(logprobs)
                confidence = max(0.0, min(1.0, 1.0 - (avg_entropy / 10.8)))
                perplexity = float(np.exp(avg_entropy))
                logger.info(
                    "📊 FallbackInferenceAdapter: Using real logprobs from cache."
                )
                return {
                    "entropy": round(avg_entropy, 4),
                    "perplexity": round(perplexity, 4),
                    "confidence": round(confidence, 4),
                }
        return self._fallback_call("calculate_uncertainty", prompt, completion)

    # --- Vision Modality ---
    def calculate_visual_similarity(
        self, query: str, item_id: str, media_type: str
    ) -> float:
        res = self._fallback_call(
            "calculate_visual_similarity", query, item_id, media_type
        )
        return float(res)

    def get_image_embedding(
        self, image_data: bytes, model_id: Optional[str] = None
    ) -> List[float]:
        """Embedding image. Même règle que ses deux jumelles ci-dessous : une
        panne se lève, elle ne se déguise pas en `[]` — et le repli a lieu
        AVANT la levée : voir `result_policy.EMPTY_IS_FAILURE`.
        """
        return self._fallback_call("get_image_embedding", image_data, model_id)

    def get_text_embedding_clip(self, text: str, model_id: str) -> List[float]:
        """Tour TEXTE du modèle CLIP demandé. Échoue fort, jamais `[]` — et le
        repli a lieu AVANT la levée : voir `result_policy.EMPTY_IS_FAILURE`."""
        return self._fallback_call("get_text_embedding_clip", text, model_id)

    def get_character_embedding(self, image_data: bytes) -> List[float]:
        """Embedding CCIP. Même règle : une panne se lève, elle ne se déguise
        pas — et le repli a lieu AVANT la levée : voir
        `result_policy.EMPTY_IS_FAILURE`."""
        return self._fallback_call("get_character_embedding", image_data)

    def classify_image(
        self,
        image_data: bytes,
        candidate_labels: List[str],
        model_id: Optional[str] = None,
    ) -> Dict[str, float]:
        return self._fallback_call(
            "classify_image", image_data, candidate_labels, model_id
        )

    def detect_objects(
        self,
        image_data: bytes,
        candidate_queries: List[str],
        model_id: Optional[str] = None,
    ) -> List[Dict]:
        return self._fallback_call(
            "detect_objects", image_data, candidate_queries, model_id
        )

    def get_video_temporal_embeddings(self, video_data: bytes) -> List[Dict[str, Any]]:
        return self._fallback_call("get_video_temporal_embeddings", video_data)

    def localize_video_actions(
        self, video_data: bytes, action_queries: List[str]
    ) -> List[Dict[str, Any]]:
        return self._fallback_call("localize_video_actions", video_data, action_queries)

    def transform_image_to_anime(
        self, image_data: bytes, studio_style: str, prompt: str = ""
    ) -> str:
        return self._fallback_call(
            "transform_image_to_anime", image_data, studio_style, prompt
        )

    def transform_video_to_anime(
        self, video_data: bytes, studio_style: str, prompt: str = ""
    ) -> str:
        return self._fallback_call(
            "transform_video_to_anime", video_data, studio_style, prompt
        )

    def generate_sprite(self, prompt: str, style: str = "") -> str:
        """Sprite de personnage. La chaîne DÉLÈGUE au lieu de fabriquer le
        prompt : `brain_api`, `unified` et `ImageGenMixin` mettent chacun le
        leur en forme différemment avant d'appeler leur propre
        `generate_image`. Une URL vide n'est utilisable par aucun
        consommateur, d'où l'entrée dans `result_policy.EMPTY_IS_FAILURE` —
        et le repli a lieu AVANT la levée.

        Contrairement à `FallbackInferenceAdapter.generate_image`, il n'y a
        PAS de bascule vers le worker auto-hébergé : celui-ci reçoit un prompt
        brut, sans la mise en forme « sprite » que chaque adaptateur applique,
        et rendrait donc une image ordinaire. À trancher séparément.
        """
        return self._fallback_call("generate_sprite", prompt, style)

    def process_manga_page(self, image_data: bytes) -> Dict[str, Any]:
        """Même règle que `get_image_embedding` et ses jumelles : une panne se
        lève, elle ne se déguise pas en `{}`. Un OCR qui trouve vraiment
        « aucun texte » rend toujours un dict non vide (`status`/`text`/
        `layout` -- voir MangaOcrMixin, MangaOCRAdapter) : seul un échec
        total de `_fallback_call` produit un dict vide -- et le repli a lieu
        AVANT la levée : voir `result_policy.EMPTY_IS_FAILURE`.
        """
        return self._fallback_call("process_manga_page", image_data)

    def translate_manga_page(
        self, image_data: bytes, target_lang: str = "Français"
    ) -> Dict[str, Any]:
        """Même règle : un échec total se lève, il ne se déguise pas en `{}`
        — et le repli a lieu AVANT la levée : voir
        `result_policy.EMPTY_IS_FAILURE`."""
        return self._fallback_call("translate_manga_page", image_data, target_lang)

    def inpaint_text_bubbles(
        self, image_data: bytes, text_placements: List[Dict]
    ) -> str:
        """Même règle : un in-painting réussi rend toujours une image non
        vide — et le repli a lieu AVANT la levée : voir
        `result_policy.EMPTY_IS_FAILURE`."""
        return self._fallback_call("inpaint_text_bubbles", image_data, text_placements)

    def generate_image_description(self, image_data: bytes, prompt: str = "") -> str:
        return self._fallback_call("generate_image_description", image_data, prompt)

    def generate_video_description(self, video_data: bytes, prompt: str = "") -> str:
        return self._fallback_call("generate_video_description", video_data, prompt)

    def visual_rerank(
        self, query: str, image_urls: List[str], system_prompt: str = ""
    ) -> List[Dict[str, Any]]:
        return self._fallback_call("visual_rerank", query, image_urls, system_prompt)

    def get_multimodal_late_interaction(self, image_data: bytes) -> List[List[float]]:
        return self._fallback_call("get_multimodal_late_interaction", image_data)

    # --- Audio Modality ---
    def generate_soundscape(
        self, video_metadata: Dict[str, Any], prompt: Optional[str] = None
    ) -> str:
        return self._fallback_call("generate_soundscape", video_metadata, prompt)

    def clone_voice(
        self, text: str, reference_audio: bytes, language: str = "fr"
    ) -> bytes:
        return self._fallback_call("clone_voice", text, reference_audio, language)

    def speech_to_speech(self, audio_input: bytes, system_prompt: str = "") -> bytes:
        return self._fallback_call("speech_to_speech", audio_input, system_prompt)

    # --- Spatial 3D Modality ---
    def estimate_depth(self, image_data: bytes) -> bytes:
        return self._fallback_call("estimate_depth", image_data)

    def generate_3d_scene(
        self, image_data: bytes, depth_map: bytes, mode: str = "gaussian_splatting"
    ) -> Dict[str, Any]:
        return self._fallback_call("generate_3d_scene", image_data, depth_map, mode)
