import logging
from typing import Any, Dict, Optional, Type

from pydantic import BaseModel

from ...ports.inference_port import InferencePort
from ...ports.usage_port import UsagePort
from ...ports.user_context_port import UserContextPort
from ..exceptions import InferenceError, ParsingError
from .prompt_manager import PromptManager

logger = logging.getLogger("animetix." + __name__)

# --- OPENTELEMETRY TRACING ---
try:
    from opentelemetry import trace  # noqa: E402
    from opentelemetry.trace import Status, StatusCode  # noqa: E402, F401

    tracer = trace.get_tracer("animetix.llm_service")
except ImportError as e:
    logger.warning(f"Handled error: {e}")
    tracer = None


class LLMService:
    def __init__(
        self,
        inference_engine: InferencePort,
        prompt_manager: PromptManager,
        usage_port: Optional[UsagePort] = None,
        slm_engine: Optional[InferencePort] = None,
        vision_engine: Optional[InferencePort] = None,
        obs_service=None,
        user_context_port: Optional[UserContextPort] = None,
    ):
        self.inference_engine = inference_engine
        self.slm_engine = slm_engine or inference_engine  # Fallback to main if no SLM
        self.vision_engine = (
            vision_engine or inference_engine
        )  # Fallback to main if no Vision
        self.prompt_manager = prompt_manager
        self.usage_port = usage_port
        self.obs_service = obs_service
        self.user_context_port = user_context_port

    def generate(
        self,
        prompt: str,
        system_prompt: str = "",
        forbidden_terms: Optional[list] = None,
        use_slm: bool = False,
        thinking_budget: int = 0,
        thinking_mode: bool = False,
        user_id: Optional[int] = None,
        tier: str = "free",
        think: Optional[bool] = None,
    ) -> str:
        # --- QUOTA CHECK ---
        # Explicit user_id/tier args take priority; otherwise resolve the ambient
        # request user via the injected port (no direct reach into Django middleware).
        if not user_id and self.user_context_port:
            user_id = self.user_context_port.get_current_user_id()
            tier = self.user_context_port.get_current_user_tier()

        if user_id and self.usage_port:
            if not self.usage_port.check_quota(user_id, tier):
                from ..exceptions import QuotaExceededError

                raise QuotaExceededError("You have reached your daily AI limit.")

        import time

        start_time = time.time()

        span = None
        if tracer:
            span = tracer.start_span("LLMService.generate")
            span.set_attribute("llm.prompt", prompt[:1000])
            span.set_attribute("llm.system_prompt", system_prompt[:1000])
            span.set_attribute("llm.use_slm", use_slm)
            span.set_attribute("llm.thinking_mode", thinking_mode)
            span.set_attribute("llm.thinking_budget", thinking_budget)

        try:
            engine = self.slm_engine if use_slm else self.inference_engine
            response = engine.generate(
                prompt,
                system_prompt,
                thinking_budget=thinking_budget,
                thinking_mode=thinking_mode,
                include_logprobs=True,
                # `False` coupe la réflexion cachée du modèle servi ; `None`
                # n'envoie rien (le moteur garde son comportement).
                **({"think": think} if think is not None else {}),
            )
            latency = time.time() - start_time

            # The engine returns an InferenceResponse; keep backward compatibility
            # with engines/mocks that return a raw string.
            raw_text = getattr(response, "text", response)
            text: str = raw_text if isinstance(raw_text, str) else str(raw_text)
            # Un échec doux (`InferenceResponse.failure`, is_error=True) porte
            # son motif dans `text`. Le renvoyer comme une génération réussie
            # faisait publier la panne à tout appelant qui fait confiance à la
            # chaîne : le 2026-09-12, les 16 résumés de la carte du monde en
            # prod étaient « Échec critique : Tous les moteurs LLM ont échoué…
            # API key not valid… », détail de l'erreur compris. Un échec est une
            # exception, comme une réponse vide l'est déjà.
            if getattr(response, "is_error", False):
                raise InferenceError(text or "Engine reported a failure")
            if not text:
                raise InferenceError("Engine returned empty response")

            if span:
                span.set_attribute("llm.response", text[:1000])
                span.set_attribute("llm.latency", latency)
                span.set_status(Status(StatusCode.OK))
                span.end()
                span = None

            # --- W&B OBSERVABILITY ---
            if self.obs_service:
                tokens = (len(prompt) + len(system_prompt) + len(text)) // 4
                model_id = getattr(engine, "model_name", "local-llama")
                self.obs_service.log_inference(
                    model_id, latency, tokens, metadata={"slm": use_slm}
                )

            # --- TOKEN TRACKING ---
            if self.usage_port:
                in_tokens, out_tokens, _ = self._get_token_usage(
                    response, prompt, system_prompt
                )
                engine_name = getattr(engine, "model_name", "brain-api")
                if use_slm:
                    engine_name += "-slm"
                self.usage_port.log_usage(
                    engine_name,
                    input_tokens=in_tokens,
                    output_tokens=out_tokens,
                    user_id=user_id,
                )

            # --- LLM GUARDRAILS (Sanitization) ---
            if forbidden_terms:
                import re

                for term in forbidden_terms:
                    if not term:
                        continue
                    # Remplacement insensible à la casse avec regex
                    pattern = re.compile(re.escape(term), re.IGNORECASE)
                    if pattern.search(text):
                        text = pattern.sub("[CENSURÉ]", text)

            return text
        except Exception as e:
            logger.error(
                f"AI Generation failed: {str(e)}",
                extra={"context": {"prompt": prompt[:200], "use_slm": use_slm}},
            )
            if span:
                span.set_status(Status(StatusCode.ERROR, description=str(e)))
                span.end()
            if type(e).__name__ == "InferenceTimeoutError":
                raise e
            raise InferenceError(
                f"AI Generation failed: {str(e)}",
                context={"original_error": str(e)},
            ) from e

    def stream_generate(
        self,
        prompt: str,
        system_prompt: str = "",
        use_slm: bool = False,
        thinking_budget: int = 0,
        thinking_mode: bool = False,
        **kwargs,
    ):
        """Version streaming de la génération, supportant le routage SLM."""
        engine = self.slm_engine if use_slm else self.inference_engine
        yield from engine.stream_generate(
            prompt,
            system_prompt,
            thinking_budget=thinking_budget,
            thinking_mode=thinking_mode,
            **kwargs,
        )

    async def astream_generate(
        self,
        prompt: str,
        system_prompt: str = "",
        use_slm: bool = False,
        thinking_budget: int = 0,
        thinking_mode: bool = False,
        **kwargs,
    ):
        """Variante async de stream_generate (routage SLM)."""
        engine = self.slm_engine if use_slm else self.inference_engine
        async for chunk in engine.astream_generate(
            prompt,
            system_prompt,
            thinking_budget=thinking_budget,
            thinking_mode=thinking_mode,
            **kwargs,
        ):
            yield chunk

    def generate_structured(
        self,
        prompt: str,
        schema: Type[BaseModel],
        system_prompt: str = "",
        use_slm: bool = False,
        think: Optional[bool] = None,
    ) -> Any:
        """Génère une réponse structurée (JSON) avec une tentative de correction automatique en cas d'échec."""
        res = self.generate(
            prompt, system_prompt=system_prompt, use_slm=use_slm, think=think
        )
        try:
            return self._parse_json(res, schema)
        except ParsingError as e:
            logger.warning(f"Initial JSON parsing failed, attempting retry: {e}")
            return self._retry_json(
                prompt, res, str(e), schema, system_prompt, use_slm, think=think
            )

    def _parse_json(self, text: str, schema: Type[BaseModel]) -> Any:
        from core.utils.json_utils import extract_and_validate_json

        try:
            return extract_and_validate_json(text, schema)
        except Exception as e:
            raise ParsingError(f"Failed to parse or validate JSON: {str(e)}") from e

    def _retry_json(
        self,
        original_prompt: str,
        malformed_output: str,
        error_msg: str,
        schema: Type[BaseModel],
        system_prompt: str,
        use_slm: bool,
        think: Optional[bool] = None,
    ) -> Any:
        """Tente de corriger un JSON malformé en demandant explicitement une correction à l'IA."""
        fix_prompt = (
            f"Tu as précédemment retourné un JSON invalide. Voici l'erreur : {error_msg}\n"
            f"Voici ton contenu malformé :\n{malformed_output}\n\n"
            f"S'il te plaît, corrige-le et retourne UNIQUEMENT le JSON valide correspondant au schéma suivant :\n"
            f"{schema.model_json_schema()}"
        )

        # On utilise souvent un modèle plus rapide/robuste pour la correction
        res = self.generate(
            fix_prompt,
            system_prompt="Tu es un expert en correction de JSON. Retourne uniquement du JSON valide.",
            use_slm=use_slm,
            think=think,
        )
        try:
            return self._parse_json(res, schema)
        except ParsingError as e:
            logger.error(
                f"JSON retry failed: {e}", extra={"context": {"output": res[:500]}}
            )
            raise ParsingError(f"JSON recovery failed after retry: {str(e)}") from e

    def generate_fusion_scenario(
        self,
        media_type: str,
        item1: Dict,
        item2: Dict,
        language: str,
        chaos_level: int = 50,
        universe_balance: int = 50,
        art_style: str = "Cyberpunk",
    ) -> str:
        """Génère un synopsis de fusion avec des paramètres créatifs via PromptManager."""
        balance_instruction = ""
        if universe_balance < 40:
            balance_instruction = f"L'univers de {item1['title']} doit dominer."
        elif universe_balance > 60:
            balance_instruction = f"L'univers de {item2['title']} doit dominer."
        else:
            balance_instruction = (
                "Les deux univers doivent être parfaitement équilibrés."
            )

        chaos_instruction = (
            "Garde un récit très logique et ancré dans le lore."
            if chaos_level < 30
            else (
                "N'hésite pas à être abstrait et à briser le 4ème mur."
                if chaos_level > 70
                else "Mélange les concepts de manière créative."
            )
        )

        prompt, system = self.prompt_manager.get_prompt(
            "fusion_scenario",
            media_type=media_type,
            item_a=item1["title"],
            item_b=item2["title"],
            language=language,
            art_style=art_style,
            balance_instruction=balance_instruction,
            chaos_level=chaos_level,
            chaos_instruction=chaos_instruction,
        )

        return self.generate(
            prompt,
            system_prompt=system,
            forbidden_terms=[item1["title"], item2["title"]],
        )

    def generate_paradox_explanation(
        self,
        media_type: str,
        item_a: str,
        item_b: str,
        intruder: str,
        use_slm: bool = True,
    ) -> str:
        prompt = self.prompt_manager.get_prompt(
            "paradox_explanation",
            media_type=media_type,
            item_a=item_a,
            item_b=item_b,
            intruder=intruder,
        )
        return self.generate(
            prompt, use_slm=use_slm, forbidden_terms=[item_a, item_b, intruder]
        )

    def generate_emojis(self, media_type: str, title: str, description: str) -> str:
        prompt = self.prompt_manager.get_prompt(
            "generate_emojis",
            media_type=media_type,
            title=title,
            description=description[:200],
        )
        return self.generate(prompt)

    def ask_oracle(
        self, media_type: str, title: str, question: str, thinking_mode: bool = False
    ) -> str:
        prompt, system = self.prompt_manager.get_prompt(
            "ask_oracle", media_type=media_type, title=title, question=question
        )
        return self.generate(prompt, system, thinking_mode=thinking_mode)

    def ask_oracle_stream(
        self, media_type: str, title: str, question: str, thinking_mode: bool = False
    ):
        """Version streaming de l'Oracle."""
        prompt, system = self.prompt_manager.get_prompt(
            "ask_oracle", media_type=media_type, title=title, question=question
        )
        yield from self.inference_engine.stream_generate(
            prompt, system, thinking_mode=thinking_mode
        )

    async def aask_oracle_stream(
        self, media_type: str, title: str, question: str, thinking_mode: bool = False
    ):
        """Variante async de ask_oracle_stream (consomme astream_generate)."""
        prompt, system = self.prompt_manager.get_prompt(
            "ask_oracle", media_type=media_type, title=title, question=question
        )
        async for chunk in self.inference_engine.astream_generate(
            prompt, system, thinking_mode=thinking_mode
        ):
            yield chunk

    def propose_next_question(
        self, media_type: str, history: str, candidates: list
    ) -> str:
        prompt = self.prompt_manager.get_prompt(
            "akinetix_next_question",
            media_type=media_type,
            history=history,
            candidates=candidates[:10],
        )
        return self.generate(prompt)

    def generate_undercover_clue(
        self, media_type: str, item_a: str, item_b: str
    ) -> str:
        prompt, system = self.prompt_manager.get_prompt(
            "undercover_clue", media_type=media_type, item_a=item_a, item_b=item_b
        )
        return self.generate(
            prompt, system_prompt=system, forbidden_terms=[item_a, item_b]
        )

    def explain_relationship(
        self, source_name: str, target_name: str, rel_type: str
    ) -> str:
        prompt, system = self.prompt_manager.get_prompt(
            "explain_link",
            source_name=source_name,
            target_name=target_name,
            rel_type=rel_type,
        )
        return self.generate(prompt, system_prompt=system)

    def get_status(self) -> dict:
        return self.inference_engine.health_check()

    def _get_token_usage(
        self, response_obj: Any, prompt: str, system_prompt: str
    ) -> tuple[int, int, int]:
        """Extrait l'usage des tokens depuis les métadonnées ou utilise une heuristique."""
        if hasattr(response_obj, "metadata") and response_obj.metadata.usage:
            usage = response_obj.metadata.usage
            in_t = usage.get("prompt_tokens", 0)
            out_t = usage.get("completion_tokens", 0)
            total = usage.get("total_tokens", in_t + out_t)
            if in_t > 0 or out_t > 0:
                return in_t, out_t, total

        # Heuristique fallback
        in_t = (len(prompt) + len(system_prompt)) // 4
        out_t = len(response_obj.text) // 4
        return in_t, out_t, in_t + out_t
