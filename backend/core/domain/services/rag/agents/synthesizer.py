from typing import Optional

from core.domain.services.llm_service import LLMService
from core.domain.services.prompt_manager import PromptManager


class ResponseSynthesizer:
    """Agent responsable de la génération de la réponse finale."""

    def __init__(self, llm_service: LLMService, prompt_manager: PromptManager):
        self.llm_service = llm_service
        self.prompt_manager = prompt_manager

    async def asynthesize_stream(
        self,
        query: str,
        context: str,
        thinking_budget: int = 0,
        thinking_mode: bool = False,
        use_slm: bool = False,
        correction_feedback: Optional[str] = None,
        language: str = "Français",
        xai_collector=None,
    ):
        """Diffuse la synthese finale (LLM streaming off-loop via astream_generate).

        Seule variante : la jumelle synchrone `synthesize_stream` a ete supprimee
        le 2026-08-15, sans appelant en production.
        """
        prompt_key = (
            "synthesizer_correction" if correction_feedback else "synthesizer_final"
        )
        syn_prompt, syn_sys = self.prompt_manager.get_prompt(
            prompt_key,
            query=query,
            context=context,
            feedback=correction_feedback,
            language=language,
        )

        if xai_collector:
            xai_collector.log_agent_thought(
                "Synthesizer", f"Génération de la réponse finale ({language})"
            )

        async for chunk in self.llm_service.astream_generate(
            syn_prompt,
            syn_sys,
            use_slm=use_slm,
            thinking_budget=thinking_budget,
            thinking_mode=thinking_mode,
        ):
            yield chunk
