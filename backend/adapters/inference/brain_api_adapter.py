import base64
import logging
import os
from typing import Any, Dict, List, Optional

import httpx
from adapters.inference.reachability_health_mixin import ReachabilityHealthCheckMixin
from core.domain.entities.ai_schemas import (
    InferenceMetadata,
    InferenceResponse,
    TokenLogProb,
)
from core.domain.exceptions import ConfigurationError, InferenceError
from core.ports.inference_port import InferenceNotImplementedError, InferencePort
from core.ports.usage_port import UsagePort
from core.utils.inference_config import check_brain_config
from core.utils.security import safe_http_request

logger = logging.getLogger("animetix.inference.brain")


class BrainAPIAdapter(ReachabilityHealthCheckMixin, InferencePort):
    """
    Client pour l'API centrale d'Animetix (Brain), orchestrant les modèles SOTA.
    """

    def __init__(
        self,
        api_url: Optional[str] = None,
        api_key: Optional[str] = None,
        usage_port: Optional[UsagePort] = None,
        model: Optional[str] = None,
    ):
        super().__init__(usage_port=usage_port)
        self.api_url = api_url or os.getenv("BRAIN_API_URL")
        config_error = check_brain_config(self.api_url)
        if config_error:
            raise ConfigurationError(config_error)
        self.api_key = api_key or os.getenv("BRAIN_API_KEY")
        # Tag servi par le brain pour CET adaptateur. None = le modèle par défaut du
        # brain. Permet d'épingler un rôle (modération) sur un modèle plus petit sans
        # dupliquer l'adaptateur ni router côté serveur.
        self.model = model

    def _get_headers(self) -> Dict[str, str]:
        return {"X-API-Key": self.api_key} if self.api_key else {}

    @staticmethod
    def _b64(data: bytes) -> str:
        return base64.b64encode(data).decode("utf-8")

    def _post(
        self,
        path: str,
        body: Dict[str, Any],
        key: Optional[str] = None,
        *,
        what: str,
    ) -> Any:
        """Le seul point de sortie HTTP pour les appels de données.

        Seule exception, délibérée : `health_check`, qui est un ping GET de
        vivacité porté par `_http_ping_health` et dont la sémantique est autre
        (il lit le verdict que le brain porte sur lui-même). Tout le reste —
        génération, embeddings, classification, modération — passe ici.

        `safe_http_request` ne vérifie pas le code de retour, et cette classe ne
        l'a jamais fait non plus : un brain qui 404 — le tag de modèle non baké
        de l'incident prod — traversait jusqu'à `data["clé"]` et ressortait en
        `KeyError`, indiscernable d'un changement de format côté serveur.

        L'exception est re-levée TELLE QUELLE, jamais enveloppée : les
        appelants de `FallbackInferenceAdapter` distinguent une panne de
        transport d'un `InferenceNotImplementedError`, et les tests de cet
        adaptateur attendent l'exception d'origine.
        """
        try:
            response = safe_http_request(
                "POST",
                f"{self.api_url}{path}",
                json=body,
                headers=self._get_headers(),
            )
            response.raise_for_status()
            data = response.json()
            return data if key is None else data[key]
        except Exception as e:
            logger.error(f"BrainAPI {what} failed: {e}")
            raise

    def generate(
        self,
        prompt: str,
        system_prompt: str = "Tu es un expert en Anime, Manga et culture Otaku.",
        thinking_budget: int = 0,
        thinking_mode: bool = False,
        include_logprobs: bool = False,
        **kwargs,
    ) -> InferenceResponse:
        """Appelle l'API Brain pour générer du texte."""
        if not self.api_url:
            raise ValueError("Brain API URL not configured")

        payload = {
            "prompt": prompt,
            "system_prompt": system_prompt,
            "thinking_budget": thinking_budget,
            "thinking_mode": thinking_mode,
            "include_logprobs": include_logprobs,
            **kwargs,
        }

        if self.model and "model" not in payload:
            payload["model"] = self.model

        # _post journalise déjà "BrainAPI Generation failed" et relève tel
        # quel : pas de try/except ici, un second log dupliquerait la ligne
        # sur chaque échec et fausserait tout comptage d'erreurs basé sur les
        # logs.
        data = self._post("/generate", payload, what="Generation")

        self._log_usage(
            engine="brain:api",
            input_tokens=data.get("usage", {}).get("prompt_tokens", 0),
            output_tokens=data.get("usage", {}).get("completion_tokens", 0),
            allocated_budget=thinking_budget,
        )

        logprobs = None
        if "logprobs" in data and data["logprobs"] is not None:
            logprobs = [
                TokenLogProb(token=lp["token"], logprob=lp["logprob"])
                for lp in data["logprobs"]
            ]

        metadata = InferenceMetadata(
            logprobs=logprobs,
            usage=data.get("usage"),
            thinking=data.get("thinking"),
        )
        return InferenceResponse(text=data["text"], metadata=metadata)

    def stream_generate(
        self,
        prompt: str,
        system_prompt: str = "Tu es un expert en Anime, Manga et culture Otaku.",
        thinking_budget: int = 0,
        thinking_mode: bool = False,
        include_logprobs: bool = False,
        **kwargs,
    ):
        """Appelle l'API Brain pour générer du texte en streaming."""
        if not self.api_url:
            raise ValueError("Brain API URL not configured")

        payload = {
            "prompt": prompt,
            "system_prompt": system_prompt,
            "thinking_budget": thinking_budget,
            "thinking_mode": thinking_mode,
            "include_logprobs": include_logprobs,
            **kwargs,
        }

        try:
            with httpx.stream(
                "POST",
                f"{self.api_url}/stream_generate",  # Assuming a dedicated streaming endpoint
                json=payload,
                headers=self._get_headers(),
                timeout=None,  # Streaming responses can take a long time  # nosec B113
            ) as response:
                response.raise_for_status()
                for (
                    chunk
                ) in response.iter_text():  # Or iter_bytes() if chunks are not text
                    yield InferenceResponse(text=chunk)
        except httpx.HTTPStatusError as e:
            logger.error(f"BrainAPI Streaming Generation HTTP error: {e}")
            raise
        except httpx.RequestError as e:
            logger.error(f"BrainAPI Streaming Generation network error: {e}")
            raise
        except Exception as e:
            logger.error(f"BrainAPI Streaming Generation failed: {e}")
            raise

    async def astream_generate(
        self,
        prompt: str,
        system_prompt: str = "Tu es un expert en Anime, Manga et culture Otaku.",
        thinking_budget: int = 0,
        thinking_mode: bool = False,
        include_logprobs: bool = False,
        **kwargs,
    ):
        """Appelle l'API Brain pour générer du texte en streaming de façon asynchrone."""
        if not self.api_url:
            raise ValueError("Brain API URL not configured")

        payload = {
            "prompt": prompt,
            "system_prompt": system_prompt,
            "thinking_budget": thinking_budget,
            "thinking_mode": thinking_mode,
            "include_logprobs": include_logprobs,
            **kwargs,
        }

        try:
            async with httpx.AsyncClient() as client:
                async with client.stream(
                    "POST",
                    f"{self.api_url}/stream_generate",
                    json=payload,
                    headers=self._get_headers(),
                    timeout=None,
                ) as response:
                    response.raise_for_status()
                    async for chunk in response.aiter_text():
                        yield InferenceResponse(text=chunk)
        except httpx.HTTPStatusError as e:
            logger.error(f"BrainAPI Streaming Generation HTTP error: {e}")
            raise
        except httpx.RequestError as e:
            logger.error(f"BrainAPI Streaming Generation network error: {e}")
            raise
        except Exception as e:
            logger.error(f"BrainAPI Streaming Generation failed: {e}")
            raise

    def get_text_embedding(self, text: str) -> List[float]:
        """Appelle l'API Brain pour générer un embedding."""
        embedding = self._post(
            "/v1/embeddings", {"text": text}, key="embedding", what="Embedding"
        )
        self._log_usage(engine="brain:embeddings", units=1)
        return embedding

    def generate_image(self, prompt: str, style: str = "") -> str:
        return self._post(
            "/vision/generate",
            {"prompt": prompt, "style": style},
            key="image_url_or_b64",
            what="Image Generation",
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
        )

    def get_video_temporal_embeddings(self, video_data: bytes) -> List[Dict[str, Any]]:
        return self._post(
            "/video/embeddings",
            {"video": self._b64(video_data)},
            key="embeddings",
            what="Video Embeddings",
        )

    def localize_video_actions(
        self, video_data: bytes, action_queries: List[str]
    ) -> List[Dict[str, Any]]:
        return self._post(
            "/video/localize",
            {"video": self._b64(video_data), "queries": action_queries},
            key="actions",
            what="Video Localization",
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
        )

    def generate_soundscape(
        self, video_metadata: Dict[str, Any], prompt: Optional[str] = None
    ) -> str:
        return self._post(
            "/audio/generate/soundscape",
            {"video_metadata": video_metadata, "prompt": prompt},
            key="audio_url_or_b64",
            what="Soundscape",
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
        )
        return base64.b64decode(audio_b64)

    def speech_to_speech(self, audio_input: bytes, system_prompt: str = "") -> bytes:
        audio_b64 = self._post(
            "/audio/speech-to-speech",
            {"audio": self._b64(audio_input), "system_prompt": system_prompt},
            key="audio_b64",
            what="Speech-to-Speech",
        )
        return base64.b64decode(audio_b64)

    def estimate_depth(self, image_data: bytes) -> bytes:
        depth_b64 = self._post(
            "/vision/depth",
            {"image": self._b64(image_data)},
            key="depth_b64",
            what="Depth Estimation",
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
        )

    def process_manga_page(self, image_data: bytes) -> Dict[str, Any]:
        return self._post(
            "/vision/manga/process",
            {"image": self._b64(image_data)},
            what="Manga Processing",
        )

    def translate_manga_page(
        self, image_data: bytes, target_lang: str = "Français"
    ) -> Dict[str, Any]:
        return self._post(
            "/vision/manga/translate",
            {"image": self._b64(image_data), "target_lang": target_lang},
            what="Manga Translation",
        )

    def inpaint_text_bubbles(
        self, image_data: bytes, text_placements: List[Dict]
    ) -> str:
        return self._post(
            "/vision/manga/inpaint",
            {"image": self._b64(image_data), "text_placements": text_placements},
            key="image_url_or_b64",
            what="Manga In-painting",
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
        )

    def rerank_documents(self, query: str, documents: List[str]) -> List[float]:
        return self._post(
            "/v1/rerank",
            {"query": query, "documents": documents},
            key="scores",
            what="Document Rerank",
        )

    def get_diagnostics(self, prompt: str, completion: str) -> Dict[str, Any]:
        return self._post(
            "/diagnostics",
            {"prompt": prompt, "completion": completion},
            key="diagnostics",
            what="Diagnostics",
        )

    def calculate_uncertainty(self, prompt: str, completion: str) -> Dict[str, float]:
        return self._post(
            "/uncertainty",
            {"prompt": prompt, "completion": completion},
            key="uncertainty_metrics",
            what="Uncertainty",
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
        )

    def get_multimodal_late_interaction(self, image_data: bytes) -> List[List[float]]:
        return self._post(
            "/vision/late-interaction",
            {"image": self._b64(image_data)},
            key="embeddings",
            what="Late Interaction",
        )

    def moderate_content(self, text: str, categories: List[str]) -> Dict[str, Any]:
        body: Dict[str, Any] = {"text": text, "categories": categories}
        if self.model:
            body["model"] = self.model
        try:
            # Passe par `_post` comme les autres appels : c'est ce qui apporte
            # `raise_for_status`. Sans lui, un corps d'erreur contenant
            # fortuitement une clé `moderation` — page de proxy, réponse
            # dégradée d'une passerelle — était servi comme un verdict. Or un
            # verdict de modération décide si on bloque un utilisateur.
            return self._post("/moderate", body, "moderation", what="Moderation")
        except Exception:
            # `_post` a déjà journalisé. Le repli sur l'implémentation de base
            # est délibéré et inchangé : une modération indisponible ne doit pas
            # faire échouer l'appel, elle doit être refaite par le modèle.
            return super().moderate_content(text, categories)

    def health_check(self) -> dict:
        # Single HTTP-ping reachability probe; httpx.get is resolved here so the
        # module-level patch in the tests still applies (see the mixin docstring).
        probe = self._http_ping_health(
            httpx.get,
            f"{self.api_url}/health",
            timeout=5.0,
            engine="BrainAPI",
            with_latency=True,
            ok_extra=lambda res: {"remote_status": res.json().get("status", "online")},
        )
        # A 200 only proves the brain's FastAPI answered. The brain grades ITS
        # OWN engine in the body (e.g. "degraded" when Ollama does not serve the
        # configured model), and that verdict is the one that matters: trusting
        # the status code alone is what kept a brain that 404ed on every
        # generation in the FallbackAdapter rotation.
        # Only an explicit, well-formed negative verdict demotes the adapter: a
        # body that could not be parsed is missing evidence, not bad news.
        remote = probe.get("remote_status")
        if (
            probe["status"] == "online"
            and isinstance(remote, str)
            and remote != "online"
        ):
            logger.warning(
                "BrainAPI reachable but reports %s -- taking it out of rotation.",
                remote,
            )
            return self._health_status(
                remote, **{k: v for k, v in probe.items() if k != "status"}
            )
        return probe

    def generate_structured(
        self,
        prompt: str,
        response_model: type,
        system_prompt: str = "Tu es un expert en extraction de données structurées.",
        max_retries: int = 3,
    ) -> Any:
        """Brain API supporte nativement le JSON schema pour plus de précision."""
        try:
            # Si le serveur supporte nativement Pydantic/JSON Schema
            return super().generate_structured(
                prompt, response_model, system_prompt, max_retries
            )
        except Exception as e:
            logger.error(f"BrainAPI Structured Generation failed: {e}")
            raise
