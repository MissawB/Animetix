"""Capacites video de l'adaptateur Gemini.

Mixin de `GoogleGenAIAdapter` — ces methodes utilisent `self.client`,
`self.model_name` et `self._log_usage`, fournis par l'adaptateur.
"""

import logging
from typing import TYPE_CHECKING, Any, Dict, List

# Focused Mixin imports
from adapters.inference.components.json_extraction import find_json
from core.domain.exceptions import InferenceError
from core.ports.inference_port import InferenceNotImplementedError
from google.genai import types

logger = logging.getLogger("animetix.inference.google_genai")


class GoogleGenAIVideoMixin:

    # Fournis par `GoogleGenAIAdapter`, dont ce mixin est une part. Declares ici
    # pour que mypy voie le contrat : sans eux, chaque `self.client` est une
    # erreur `attr-defined`. Meme motif que `VideoAnalysisMixin`.
    if TYPE_CHECKING:
        client: Any
        model_name: str

        def _log_usage(
            self,
            engine: str,
            input_tokens: int = 0,
            output_tokens: int = 0,
            units: int = 0,
            allocated_budget: int = 0,
        ) -> None: ...
    def localize_video_actions(
        self, video_data: bytes, action_queries: List[str]
    ) -> List[Dict[str, Any]]:
        """Localise des actions spécifiques dans une vidéo via Gemini."""
        if not self.client:
            raise InferenceNotImplementedError(
                "Google GenAI client is not initialized."
            )
        video_part = types.Part.from_bytes(data=video_data, mime_type="video/mp4")

        all_actions = []
        for query in action_queries:
            prompt = (
                f"Dans cette vidéo, trouve les moments exacts (début et fin en secondes) où l'action '{query}' se produit. "
                "Réponds UNIQUEMENT au format JSON : [{'start': float, 'end': float, 'confidence': float}]. "
                "Si l'action n'est pas trouvée, réponds []."
            )
            try:
                response = self.client.models.generate_content(
                    model=self.model_name,
                    contents=[video_part, prompt],
                    config=types.GenerateContentConfig(temperature=0.1),
                )
                text = response.text
                localizations = find_json(text, array=True)
                if localizations is not None:
                    for loc in localizations:
                        loc["action"] = query
                        all_actions.append(loc)
            except Exception as e:
                logger.error(
                    f"Google GenAI Video Action Localization failed for '{query}': {e}"
                )

        if all_actions:
            self._log_usage(
                engine=f"google_genai:{self.model_name}:video_localize",
                units=len(action_queries),
            )
        return all_actions

    def get_video_temporal_embeddings(self, video_data: bytes) -> List[Dict[str, Any]]:
        """Génère des métadonnées temporelles pour une vidéo via Gemini."""
        if not self.client:
            raise InferenceNotImplementedError(
                "Google GenAI client is not initialized."
            )
        video_part = types.Part.from_bytes(data=video_data, mime_type="video/mp4")
        prompt = (
            "Analyse cette vidéo et décompose-la en segments logiques. "
            "Pour chaque segment, fournis un résumé des actions. "
            "Réponds UNIQUEMENT au format JSON : [{'start': float, 'end': float, 'summary': str}]."
        )
        try:
            response = self.client.models.generate_content(
                model=self.model_name,
                contents=[video_part, prompt],
                config=types.GenerateContentConfig(temperature=0.1),
            )
            text = response.text
            segments = find_json(text, array=True)
            if segments is not None:
                self._log_usage(
                    engine=f"google_genai:{self.model_name}:video_temporal", units=1
                )
                return segments
        except Exception as e:
            logger.error(f"Google GenAI Video Temporal Analysis failed: {e}")
            raise InferenceError(
                f"Google GenAI Video Temporal Analysis failed: {e}"
            ) from e
        return []

    def generate_video_description(
        self,
        video_data: bytes,
        prompt: str = "Décris cette vidéo d'anime de manière très détaillée.",
    ) -> str:
        """Utilise le VLM Gemini pour décrire une vidéo."""
        if not self.client:
            raise InferenceNotImplementedError(
                "Google GenAI client is not initialized."
            )

        # Gemini supporte le passage direct de bytes pour les vidéos courtes ou nécessite un upload pour les longues.
        # Pour Animetix, les clips sont généralement courts (< 1 min).
        video_part = types.Part.from_bytes(data=video_data, mime_type="video/mp4")

        try:
            response = self.client.models.generate_content(
                model=self.model_name, contents=[video_part, prompt]
            )
            text = response.text or ""
            self._log_usage(engine=f"google_genai:{self.model_name}:video", units=1)
            return text
        except Exception as e:
            logger.error(f"Error during GoogleGenAI generate_video_description: {e}")
            raise InferenceError(
                f"GoogleGenAI generate_video_description failed: {e}"
            ) from e
