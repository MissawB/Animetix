import asyncio
import logging
import os
import time
from typing import Any, Dict, List, Optional

# Focused Mixin imports
from adapters.inference.components.json_extraction import find_json
from adapters.inference.depth_estimation import DepthEstimationMixin
from adapters.inference.google_genai_video import GoogleGenAIVideoMixin
from adapters.inference.google_genai_vision import (
    GoogleGenAIVisionMixin,
    get_image_mime_type,  # noqa: F401  (re-export : des tests l'importent d'ici)
)
from adapters.inference.reachability_health_mixin import ReachabilityHealthCheckMixin
from core.domain.entities.ai_schemas import (
    InferenceMetadata,
    InferenceResponse,
    TokenLogProb,
)
from core.domain.exceptions import ConfigurationError, InferenceError
from core.ports.inference_port import InferenceNotImplementedError, InferencePort
from core.ports.usage_port import UsagePort
from core.utils.gemini_models import GEMINI_EMBEDDING, GEMINI_FLASH
from core.utils.inference_config import check_google_genai_config
from google import genai
from google.genai import types

logger = logging.getLogger("animetix.inference.google_genai")


class GoogleGenAIAdapter(
    GoogleGenAIVisionMixin,
    GoogleGenAIVideoMixin,
    ReachabilityHealthCheckMixin,
    DepthEstimationMixin,
    InferencePort,
):
    """
    Adapter for Google's Gemini models using the unified google-genai SDK.
    Supports local fallback mixins for specialized vision tasks.
    """

    def _build_generation_config(
        self,
        *,
        cache_name: Optional[str],
        system_prompt: str,
        thinking_budget: int,
        thinking_mode: bool,
        include_logprobs: bool,
    ) -> "types.GenerateContentConfig":
        """Construit la configuration d'appel, pour les trois chemins.

        `generate`, `stream_generate` et `agenerate` portaient ce bloc en triple
        exemplaire — identique à l'octet près pour les deux premiers, à une
        ligne près pour le troisième (la résolution du cache y est awaitée).
        Cette résolution reste donc chez l'appelant, qui passe `cache_name`.

        Le `system_prompt` n'est envoyé que s'il n'y a PAS de cache : le contenu
        mis en cache le porte déjà, le renvoyer serait le payer deux fois.
        """
        config_args: Dict[str, Any] = {"temperature": 0.7}
        if cache_name:
            config_args["cached_content"] = cache_name
        else:
            config_args["system_instruction"] = system_prompt

        if thinking_mode or thinking_budget > 0:
            config_args["thinking_config"] = types.ThinkingConfig(include_thoughts=True)

        if include_logprobs:
            config_args["response_logprobs"] = True
            config_args["logprobs"] = 5

        return types.GenerateContentConfig(**config_args)

    def __init__(
        self,
        api_key: Optional[str] = None,
        project: Optional[str] = None,
        location: Optional[str] = None,
        model_name: Optional[str] = None,
        vertexai: Optional[bool] = None,
        usage_port: Optional[UsagePort] = None,
    ):
        super().__init__(usage_port=usage_port)

        self.api_key = api_key or os.getenv("GEMINI_API_KEY")
        config_error = check_google_genai_config(self.api_key)
        if config_error:
            raise ConfigurationError(config_error)
        self.project = (
            project
            or os.getenv("GOOGLE_CLOUD_PROJECT")
            or os.getenv("GCP_PROJECT_ID", "animetix")
        )
        self.location = (
            location
            or os.getenv("GOOGLE_CLOUD_LOCATION")
            or os.getenv("GCP_LOCATION", "europe-west9")
        )
        self.model_name = model_name or GEMINI_FLASH
        self.embedding_model = GEMINI_EMBEDDING

        if vertexai is not None:
            self.use_vertexai = vertexai
        else:
            self.use_vertexai = not bool(self.api_key)

        try:
            if self.use_vertexai:
                logger.info(
                    f"Initializing google-genai Client with Vertex AI backend. "
                    f"Project: {self.project}, Location: {self.location}"
                )
                self.client = genai.Client(
                    vertexai=True, project=self.project, location=self.location
                )
            else:
                logger.info(
                    "Initializing google-genai Client with Developer API Key backend."
                )
                self.client = genai.Client(api_key=self.api_key)
        except Exception as e:
            logger.error(f"Failed to initialize google-genai Client: {e}")
            self.client = None

        self._context_caches: Dict[str, Any] = {}
        self.cache_ttl_seconds = int(os.getenv("GEMINI_CACHE_TTL", "300"))
        self.cache_threshold_chars = int(os.getenv("GEMINI_CACHE_THRESHOLD", "120000"))

    def get_diagnostics(self, prompt: str, completion: str) -> Dict[str, Any]:
        """Récupère les données d'activation internes simulées pour Gemini."""
        raise InferenceNotImplementedError(
            "get_diagnostics not implemented for GoogleGenAIAdapter (requires model weights access or specific API support)."
        )

    def calculate_uncertainty(self, prompt: str, completion: str) -> Dict[str, float]:
        """Calcule l'incertitude mathématique via les logprobs Gemini."""
        raise InferenceNotImplementedError(
            "calculate_uncertainty not implemented for GoogleGenAIAdapter (logprobs not directly exposed for this purpose)."
        )

    def health_check(self) -> dict:
        # Client-init reachability: no remote call — the SDK client is only built
        # when credentials resolve, so a live client means the API is reachable.
        if not self.client:
            return self._health_status("offline", reason="Client not initialized")
        return self._health_status(
            "online",
            model=self.model_name,
            backend="Vertex AI" if self.use_vertexai else "Developer API",
        )

    def get_text_embedding(self, text: str) -> List[float]:
        """Génère un embedding vectoriel pour un texte donné via Gemini."""
        if not self.client:
            raise InferenceError("Google GenAI client is not initialized.")
        try:
            res = self.client.models.embed_content(
                model=self.embedding_model,
                contents=text,
                config=types.EmbedContentConfig(task_type="RETRIEVAL_DOCUMENT"),
            )
            self._log_usage(engine=f"google_genai:{self.embedding_model}", units=1)
            return res.embeddings[0].values
        except Exception as e:
            logger.error(f"Google GenAI Embedding failed: {e}")
            raise InferenceError(f"Google GenAI Embedding failed: {e}") from e

    def generate(
        self,
        prompt: str,
        system_prompt: str = "Tu es un expert en Anime, Manga et culture Otaku.",
        thinking_budget: int = 0,
        thinking_mode: bool = False,
        include_logprobs: bool = False,
        **kwargs,
    ) -> InferenceResponse:
        if not self.client:
            raise InferenceNotImplementedError(
                "Google GenAI client is not initialized."
            )

        config = self._build_generation_config(
            cache_name=self._get_or_create_cache(system_prompt),
            system_prompt=system_prompt,
            thinking_budget=thinking_budget,
            thinking_mode=thinking_mode,
            include_logprobs=include_logprobs,
        )

        try:
            response = self.client.models.generate_content(
                model=self.model_name, contents=prompt, config=config
            )
            text = response.text or ""
            candidate = response.candidates[0] if response.candidates else None
            usage = self._get_usage_dict(response, len(prompt), len(text))
            self._log_usage(
                engine=f"google_genai:{self.model_name}",
                input_tokens=usage.get("prompt_tokens", 0),
                output_tokens=usage.get("completion_tokens", 0),
                allocated_budget=thinking_budget,
            )

            parsed_logprobs = self._parse_logprobs(candidate) if candidate else None
            thoughts = self._extract_thoughts(response)

            return InferenceResponse(
                text=text,
                metadata=InferenceMetadata(
                    logprobs=parsed_logprobs, usage=usage, thinking=thoughts
                ),
            )
        except Exception as e:
            logger.error(f"Error during GoogleGenAI generate: {e}")
            raise InferenceError(f"GoogleGenAI generate failed: {e}") from e

    def stream_generate(
        self,
        prompt: str,
        system_prompt: str = "Tu es un expert en Anime, Manga et culture Otaku.",
        thinking_budget: int = 0,
        thinking_mode: bool = False,
        include_logprobs: bool = False,
        **kwargs,
    ):
        if not self.client:
            raise InferenceNotImplementedError(
                "Google GenAI client is not initialized."
            )
        config = self._build_generation_config(
            cache_name=self._get_or_create_cache(system_prompt),
            system_prompt=system_prompt,
            thinking_budget=thinking_budget,
            thinking_mode=thinking_mode,
            include_logprobs=include_logprobs,
        )

        try:
            response_stream = self.client.models.generate_content_stream(
                model=self.model_name, contents=prompt, config=config
            )
            for chunk in response_stream:
                chunk_text = chunk.text or ""
                candidate = chunk.candidates[0] if chunk.candidates else None
                usage = self._get_usage_dict(chunk, 0, len(chunk_text))
                parsed_logprobs = self._parse_logprobs(candidate) if candidate else None
                thoughts = self._extract_thoughts(chunk)
                yield InferenceResponse(
                    text=chunk_text,
                    metadata=InferenceMetadata(
                        logprobs=parsed_logprobs, usage=usage, thinking=thoughts
                    ),
                )
        except Exception as e:
            logger.error(f"Error during GoogleGenAI stream_generate: {e}")
            raise InferenceError(f"GoogleGenAI stream_generate failed: {e}") from e

    async def astream_generate(
        self,
        prompt: str,
        system_prompt: str = "Tu es un expert en Anime, Manga et culture Otaku.",
        thinking_budget: int = 0,
        thinking_mode: bool = False,
        include_logprobs: bool = False,
        **kwargs,
    ):
        """Variante async native de stream_generate (client.aio Gemini)."""
        if not self.client:
            raise InferenceNotImplementedError(
                "Google GenAI client is not initialized."
            )
        # Seule différence des trois sites : la résolution du cache est awaitée
        # ici. Elle reste donc à l'appelant, et le reste — identique à l'octet
        # près sur les trois — passe par le constructeur commun.
        config = self._build_generation_config(
            cache_name=await asyncio.to_thread(
                self._get_or_create_cache, system_prompt
            ),
            system_prompt=system_prompt,
            thinking_budget=thinking_budget,
            thinking_mode=thinking_mode,
            include_logprobs=include_logprobs,
        )

        try:
            response_stream = await self.client.aio.models.generate_content_stream(
                model=self.model_name, contents=prompt, config=config
            )
            async for chunk in response_stream:
                chunk_text = chunk.text or ""
                candidate = chunk.candidates[0] if chunk.candidates else None
                usage = self._get_usage_dict(chunk, 0, len(chunk_text))
                parsed_logprobs = self._parse_logprobs(candidate) if candidate else None
                thoughts = self._extract_thoughts(chunk)
                yield InferenceResponse(
                    text=chunk_text,
                    metadata=InferenceMetadata(
                        logprobs=parsed_logprobs, usage=usage, thinking=thoughts
                    ),
                )
        except Exception as e:
            logger.error(f"Error during GoogleGenAI astream_generate: {e}")
            raise InferenceError(f"GoogleGenAI astream_generate failed: {e}") from e

    def generate_structured(
        self,
        prompt: str,
        response_model: type,
        system_prompt: str = "Tu es un expert en extraction de données structurées.",
        max_retries: int = 3,
    ) -> Any:
        if not self.client:
            raise InferenceNotImplementedError(
                "Google GenAI client is not initialized."
            )
        config = types.GenerateContentConfig(
            system_instruction=system_prompt,
            response_mime_type="application/json",
            response_schema=response_model,
            temperature=0.1,
        )
        for attempt in range(max_retries):
            try:
                response = self.client.models.generate_content(
                    model=self.model_name, contents=prompt, config=config
                )
                if hasattr(response, "parsed") and response.parsed is not None:
                    return response.parsed
                text = response.text
                if text:
                    data = find_json(text)
                    if data is not None:
                        if hasattr(response_model, "model_validate"):
                            return response_model.model_validate(data)
                        return data
            except Exception as e:
                logger.error(
                    f"Structured Generation failed (Attempt {attempt + 1}/{max_retries}): {e}"
                )
                if attempt == max_retries - 1:
                    raise InferenceError(
                        f"GoogleGenAI generate_structured failed: {e}"
                    ) from e
                time.sleep(1)
        raise InferenceError(
            "GoogleGenAI generate_structured failed to return valid data."
        )

    def rerank_documents(self, query: str, documents: List[str]) -> List[float]:
        """Ré-ordonne les documents via prompt LLM Gemini."""
        if not documents:
            return []
        prompt = f"Requête : {query}\n\nDocuments à évaluer :\n"
        for i, doc in enumerate(documents):
            prompt += f"ID {i} : {doc[:1000]}\n"
        prompt += "\nPour chaque document, donne un score de pertinence entre 0.0 et 1.0. Réponds avec une liste JSON : [score0, score1, ...]"
        try:
            response = self.generate(
                prompt,
                system_prompt="Tu es un système de réordonnancement (reranker) expert.",
            )
            scores = find_json(response.text, array=True)
            if scores is not None:
                if len(scores) == len(documents):
                    return [float(s) for s in scores]
        except Exception as e:
            logger.warning(f"Google GenAI Reranking failed: {e}")
        return [0.0] * len(documents)

    def generate_sprite(self, prompt: str, style: str = "") -> str:
        """Génère un sprite de personnage (généralement sur fond transparent ou blanc)."""
        raise InferenceNotImplementedError(
            "generate_sprite not implemented for GoogleGenAIAdapter"
        )

    # --- Internal Helpers ---

    def _get_or_create_cache(self, system_prompt: str) -> Optional[str]:
        if (
            not self.client
            or not system_prompt
            or len(system_prompt) < self.cache_threshold_chars
        ):
            return None
        if "gemini" not in self.model_name.lower():
            return None
        import hashlib  # noqa: E402

        context_hash = hashlib.sha256(system_prompt.encode("utf-8")).hexdigest()
        current_time = time.time()
        if context_hash in self._context_caches:
            cache_name, expire_time = self._context_caches[context_hash]
            if current_time < expire_time:
                return cache_name
            try:
                self.client.caches.delete(name=cache_name)
            except Exception as e:
                logger.warning(
                    f"Failed to delete expired Gemini context cache {cache_name}: {e}"
                )
            del self._context_caches[context_hash]
        try:
            ttl_str = f"{self.cache_ttl_seconds}s"
            cache = self.client.caches.create(
                model=self.model_name,
                config=types.CreateCachedContentConfig(
                    display_name=f"animetix_ctx_{context_hash[:8]}",
                    system_instruction=system_prompt,
                    ttl=ttl_str,
                ),
            )
            self._context_caches[context_hash] = (
                cache.name,
                current_time + self.cache_ttl_seconds,
            )
            return cache.name
        except Exception as e:
            logger.error(f"Failed to create Gemini context cache: {e}")
            return None

    def _parse_logprobs(self, candidate: Any) -> Optional[List[TokenLogProb]]:
        if not hasattr(candidate, "logprobs_result") or not candidate.logprobs_result:
            return None
        parsed_logprobs = []
        logprobs_res = candidate.logprobs_result
        chosen_candidates = getattr(logprobs_res, "chosen_candidates", []) or []
        top_candidates = getattr(logprobs_res, "top_candidates", []) or []
        for idx, chosen in enumerate(chosen_candidates):
            top_list = []
            if idx < len(top_candidates):
                step_alternatives = top_candidates[idx]
                candidates_list = getattr(
                    step_alternatives, "candidates", step_alternatives
                )
                if isinstance(candidates_list, list):
                    for alt in candidates_list:
                        top_list.append(
                            {
                                getattr(alt, "token", ""): getattr(
                                    alt, "log_probability", 0.0
                                )
                            }
                        )
            parsed_logprobs.append(
                TokenLogProb(
                    token=getattr(chosen, "token", ""),
                    logprob=getattr(chosen, "log_probability", 0.0),
                    top_logprobs=top_list if top_list else None,
                )
            )
        return parsed_logprobs

    def _extract_thoughts(self, response: Any) -> Optional[str]:
        if not response.candidates or not response.candidates[0].content:
            return None
        thoughts = []
        for part in response.candidates[0].content.parts:
            if getattr(part, "thought", False):
                text_val = getattr(part, "text", "")
                if text_val:
                    thoughts.append(text_val)
        return "\n".join(thoughts) if thoughts else None

    def _get_usage_dict(
        self, response: Any, default_prompt_len: int = 0, default_text_len: int = 0
    ) -> Dict[str, int]:
        if hasattr(response, "usage_metadata") and response.usage_metadata:
            metadata = response.usage_metadata
            return {
                "prompt_tokens": getattr(
                    metadata, "prompt_token_count", default_prompt_len // 4
                ),
                "completion_tokens": getattr(
                    metadata, "candidates_token_count", default_text_len // 4
                ),
                "total_tokens": getattr(metadata, "total_token_count", 0),
            }
        return {
            "prompt_tokens": default_prompt_len // 4,
            "completion_tokens": default_text_len // 4,
            "total_tokens": (default_prompt_len + default_text_len) // 4,
        }
