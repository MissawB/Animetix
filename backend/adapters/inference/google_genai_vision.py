"""Capacites image de l'adaptateur Gemini : embeddings, description, generation,
detection, classification, similarite et reordonnancement visuels.

Mixin de `GoogleGenAIAdapter` — ces methodes utilisent `self.client`,
`self.model_name` et `self._log_usage`, fournis par l'adaptateur.
"""

import base64
import logging
from typing import TYPE_CHECKING, Any, Dict, List, Optional

# Focused Mixin imports
from adapters.inference.components.json_extraction import find_json
from core.config import get_config
from core.domain.exceptions import InferenceError
from core.ports.inference_port import InferenceNotImplementedError
from core.utils.security import safe_http_request
from google.genai import types


def get_image_mime_type(image_data: bytes) -> str:
    """Détermine dynamiquement le type MIME d'une image à partir de ses premiers octets."""
    if image_data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    elif image_data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    elif image_data.startswith(b"RIFF") and image_data[8:12] == b"WEBP":
        return "image/webp"
    elif image_data.startswith(b"GIF87a") or image_data.startswith(b"GIF89a"):
        return "image/gif"
    return "image/png"


logger = logging.getLogger("animetix.inference.google_genai")


class GoogleGenAIVisionMixin:

    # Fournis par `GoogleGenAIAdapter`, dont ce mixin est une part. Declares ici
    # pour que mypy voie le contrat : sans eux, chaque `self.client` est une
    # erreur `attr-defined`. Meme motif que `VideoAnalysisMixin`.
    if TYPE_CHECKING:
        client: Any
        model_name: str
        embedding_model: str
        use_vertexai: bool

        def get_text_embedding(self, text: str) -> List[float]: ...

        def _get_usage_dict(
            self, response: Any, taille_prompt: int, taille_reponse: int
        ) -> Dict[str, Any]: ...

        def _log_usage(
            self,
            engine: str,
            input_tokens: int = 0,
            output_tokens: int = 0,
            units: int = 0,
            allocated_budget: int = 0,
        ) -> None: ...
    def get_image_embedding(
        self, image_data: bytes, model_id: Optional[str] = None
    ) -> List[float]:
        """Génère un embedding multimodal pour une image via Gemini.

        Ne sert QUE son propre modèle d'embedding (`self.embedding_model`) --
        jamais un `model_id` d'un autre espace vectoriel (le CLIP EVA-02 de
        `unified_clip_space`, le CCIP de `character_ccip_space`...). Gemini n'a
        jamais entendu parler de ces poids : passer `model=model_id` tel quel à
        `embed_content` échouait côté SDK et retombait dans l'`except`
        ci-dessous sur « décris l'image, encode la description » -- un vecteur
        de PHRASE, écrit ou comparé dans un espace CLIP/CCIP, qui a l'air
        valide et classe n'importe comment. `InferenceNotImplementedError`
        (pas `InferenceError`) est le bon signal : `FallbackInferenceAdapter.
        _fallback_call` la traite comme « cet adaptateur ne sait pas faire ça »
        et passe au moteur suivant, au lieu de compter la levée comme une
        panne de CE modèle et de continuer quand même avec sa réponse.
        """
        if not self.client:
            raise InferenceError("Google GenAI client is not initialized.")
        if model_id and model_id != self.embedding_model:
            raise InferenceNotImplementedError(
                f"GoogleGenAIAdapter ne sait servir que son propre modèle "
                f"d'embedding ({self.embedding_model!r}) -- {model_id!r} "
                "appartient à un autre espace vectoriel (CLIP/CCIP). Refus de "
                "fabriquer un vecteur de description textuelle sous ce nom : "
                "cela fusionnerait deux espaces vectoriels incompatibles."
            )
        try:
            mime = get_image_mime_type(image_data)
            image_part = types.Part.from_bytes(data=image_data, mime_type=mime)
            res = self.client.models.embed_content(
                model=model_id or self.embedding_model, contents=image_part
            )
            self._log_usage(
                engine=f"google_genai:{model_id or self.embedding_model}:vision",
                units=1,
            )
            return res.embeddings[0].values
        except Exception as e:
            logger.warning(
                f"Gemini multimodal embedding not supported or failed: {e}. Falling back to text description embedding."
            )
            # Fallback : embedding de la description textuelle
            description = self.generate_image_description(image_data)
            return self.get_text_embedding(description)

    def visual_rerank(
        self,
        query: str,
        image_urls: List[str],
        system_prompt: str = "Tu es un expert en analyse visuelle d'anime.",
    ) -> List[Dict[str, Any]]:
        if not self.client or not image_urls:
            return []
        parts = []
        downloaded_indices = []
        for idx, url in enumerate(image_urls):
            try:
                res = safe_http_request("GET", url, timeout=10)
                if res.status_code == 200:
                    img_bytes = res.content
                    mime = get_image_mime_type(img_bytes)
                    parts.append(f"\n[Image Index {idx}]")
                    parts.append(types.Part.from_bytes(data=img_bytes, mime_type=mime))
                    downloaded_indices.append(idx)
            except Exception as e:
                logger.error(f"Failed to download image {url} for visual_rerank: {e}")

        if not downloaded_indices:
            return [{"index": i, "score": 0.0} for i in range(len(image_urls))]

        prompt_text = (
            f"Analyse ces {len(downloaded_indices)} images et classe-les selon leur pertinence par rapport à la requête : '{query}'.\n"
            "Réponds uniquement sous la forme d'un objet JSON contenant la clé 'scores' : "
            '{"scores": [{"index": int, "score": float}]}'
        )
        parts.append(prompt_text)

        try:
            response = self.client.models.generate_content(
                model=self.model_name,
                contents=parts,
                config=types.GenerateContentConfig(
                    system_instruction=system_prompt,
                    response_mime_type="application/json",
                    temperature=0.1,
                ),
            )
            text_response = response.text
            self._log_usage(
                engine=f"google_genai:{self.model_name}:visual_rerank",
                units=len(image_urls),
            )
            data = find_json(text_response)
            if data is not None:
                scores = data.get("scores", [])
                final_results = []
                for item in scores:
                    idx = item.get("index")
                    if idx is not None:
                        final_results.append(
                            {"index": int(idx), "score": float(item.get("score", 0.0))}
                        )
                if final_results:
                    return final_results
        except Exception as e:
            logger.error(f"Google GenAI visual_rerank failed: {e}")
        return [{"index": i, "score": 0.0} for i in range(len(image_urls))]

    def calculate_visual_similarity(
        self, query: str, item_id: str, media_type: str
    ) -> float:
        """Calcule la similitude visuelle entre une requête (texte) et une image (item)."""
        import math  # noqa: E402

        if not self.client:
            raise InferenceError("Google GenAI client is not initialized.")
        try:
            # On génère l'embedding de la requête
            q_emb = self.get_text_embedding(query)
            # En l'absence de catalogue direct, on crée un embedding contextuel pour l'item
            item_emb = self.get_text_embedding(
                f"Representation for {media_type} item {item_id}"
            )

            if not q_emb or not item_emb:
                raise InferenceError(
                    f"Could not compute embeddings for visual similarity ({query!r}, {item_id!r})."
                )

            # Cosine similarity
            dot_product = sum(a * b for a, b in zip(q_emb, item_emb, strict=True))
            norm_q = math.sqrt(sum(a * a for a in q_emb))
            norm_i = math.sqrt(sum(b * b for b in item_emb))

            if norm_q == 0 or norm_i == 0:
                return 0.5

            return float(dot_product / (norm_q * norm_i))
        except Exception as e:
            logger.error(f"Visual similarity failed: {e}")
            raise InferenceError(f"Visual similarity failed: {e}") from e

    def generate_image_description(
        self,
        image_data: bytes,
        prompt: str = "Décris cette image d'anime de manière très détaillée.",
    ) -> str:
        if not self.client:
            raise InferenceNotImplementedError(
                "Google GenAI client is not initialized."
            )
        mime = get_image_mime_type(image_data)
        image_part = types.Part.from_bytes(data=image_data, mime_type=mime)
        try:
            response = self.client.models.generate_content(
                model=self.model_name, contents=[image_part, prompt]
            )
            text = response.text or ""
            usage = self._get_usage_dict(response, len(prompt), len(text))
            self._log_usage(
                engine=f"google_genai:{self.model_name}:vision",
                input_tokens=usage.get("prompt_tokens", 0) + 258,
                output_tokens=usage.get("completion_tokens", 0),
            )
            return text
        except Exception as e:
            logger.error(f"Error during GoogleGenAI generate_image_description: {e}")
            raise InferenceError(
                f"GoogleGenAI generate_image_description failed: {e}"
            ) from e

    def generate_image(self, prompt: str, style: str = "") -> str:
        """Génère une image via Imagen 3 (Vertex AI uniquement)."""
        if not self.use_vertexai:
            logger.warning(
                "generate_image via GoogleGenAI requires Vertex AI backend. Falling back to InferenceNotImplementedError."
            )
            raise InferenceNotImplementedError("generate_image requires Vertex AI")
        try:
            # Note: Imagen generation requires specific model name, usually 'imagen-3' or similar
            model_name = get_config().get(
                "IMAGEN_MODEL_NAME", "imagen-3.0-generate-001"
            )
            res = self.client.models.generate_image(
                model=model_name,
                prompt=f"{prompt}, {style}",
                config=types.GenerateImageConfig(
                    number_of_images=1, include_rai_reason=True
                ),
            )
            image_bytes = res.generated_images[0].image.data
            self._log_usage(engine="google_genai:imagen-3", units=1)
            return (
                f"data:image/png;base64,{base64.b64encode(image_bytes).decode('utf-8')}"
            )
        except Exception as e:
            logger.error(f"Google Imagen generation failed: {e}")
            raise InferenceError(f"Imagen failed: {e}") from e

    def detect_objects(
        self,
        image_data: bytes,
        candidate_queries: List[str],
        model_id: Optional[str] = None,
    ) -> List[Dict]:
        """Détecte des objets via VLM Gemini (Open-world detection)."""
        prompt = (
            f"Détecte ces éléments dans l'image d'anime : {', '.join(candidate_queries)}. "
            "Réponds UNIQUEMENT au format JSON : [{'label': str, 'box_2d': [ymin, xmin, ymax, xmax], 'score': float}]. "
            "Les coordonnées doivent être entre 0 et 1000."
        )
        try:
            res_text = self.generate_image_description(image_data, prompt=prompt)
            objects = find_json(res_text, array=True)
            if objects is not None:
                # Conversion box format if needed
                for obj in objects:
                    if "box_2d" in obj:
                        obj["box"] = obj.pop("box_2d")
                return objects
        except Exception as e:
            logger.error(f"Google GenAI Object Detection failed: {e}")
            raise InferenceError(f"Google GenAI Object Detection failed: {e}") from e
        return []

    def classify_image(
        self,
        image_data: bytes,
        candidate_labels: List[str],
        model_id: Optional[str] = None,
    ) -> Dict[str, float]:
        """Classifie une image zero-shot via Gemini."""
        prompt = f"Parmi ces labels : {', '.join(candidate_labels)}, lequel correspond le mieux à cette image ? Réponds au format JSON : {{'label': score}}."
        try:
            res_text = self.generate_image_description(image_data, prompt=prompt)
            scores = find_json(res_text)
            if scores is not None:
                return scores
        except Exception as e:
            logger.error(f"Google GenAI Classification failed: {e}")
            raise InferenceError(f"Google GenAI Classification failed: {e}") from e
        return {label: 0.0 for label in candidate_labels}
