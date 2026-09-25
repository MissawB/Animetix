import asyncio
import logging

from core.domain.entities.ai_schemas import RAGContext, RAGState, StreamStep
from core.domain.services.rag.processors.base import StateProcessor

logger = logging.getLogger("animetix.rag_workflow")

# Interrupteur de réflexion du modèle servi (famille Qwen) : sans lui, le 27B
# réfléchit en silence avant d'écrire, ce que rien n'affiche.
NO_THINK_SUFFIX = "\n/no_think"


class FallbackRagProcessor(StateProcessor):
    def __init__(self, rag_service, inference_engine, expert_facts):
        self.rag_service = rag_service
        self.inference_engine = inference_engine
        self.expert_facts = expert_facts

    async def aprocess(self, ctx: RAGContext, xai_collector=None):
        """Recherche off-loop + streaming LLM natif."""

        yield StreamStep(
            type="thought",
            content="[Fallback] Exécution d'une recherche hybride standard...",
        ).model_dump()

        expert_injections = self._get_expert_injections(ctx.query)
        results = await asyncio.to_thread(
            self.rag_service.hybrid_search, ctx.query, ctx.media_type
        )

        local_ctx_list = [
            f"- {r.get('title')}: {r.get('description', '')[:2000]}" for r in results
        ]
        if expert_injections:
            fallback_context = "\n".join(
                [f"- Fait de Repli: {f}" for f in expert_injections] + local_ctx_list
            )
        else:
            fallback_context = "\n".join(local_ctx_list)

        yield StreamStep(
            type="thought", content="[Fallback] Synthèse de la réponse de secours..."
        ).model_dump()

        # Ce texte est affiché tel quel au visiteur (aucun rendu markdown côté
        # front) : même consigne de forme que les gabarits de prompts.yaml lus
        # par un visiteur, cf. tests/core/test_visitor_facing_prompts_form.py.
        # Même règle de fond que `synthesizer_final` (décision utilisateur du
        # 2026-09-25) : le contexte d'abord, et quand il se tait, les
        # connaissances générales du modèle, signalées. Une question « simple »
        # (« Qui a réalisé Perfect Blue ? ») passe par ICI, pas par le
        # Synthétiseur : avec « UNIQUEMENT le contexte », le 27B répondait « je
        # ne sais pas » — la fiche n'a pas de réalisateur — et le visiteur payait.
        if ctx.language == "English":
            prompt = (
                "Answer the following question. Rely on the context first and "
                "keep its names, dates and facts. Where it does not answer, "
                "complete with your general knowledge of Japanese animation and "
                "say so in the text with a phrase like 'beyond the catalogue,' "
                "— never present that as coming from the context. Never answer "
                "that the context is empty or insufficient: answer the question.\n"
                f"QUESTION: {ctx.query}\nCONTEXT:\n{fallback_context}\n\n"
                "FORM: answer in prose, four sentences at most, with no markdown "
                "at all — no bold (**), no heading (#), no list (- or 1.). "
                "Your text is displayed verbatim, character by character."
            )
            system = (
                "You are an expert assistant. Be concise and factual. Reply in English."
            )
        else:
            prompt = (
                "Réponds à la question suivante. Appuie-toi d'abord sur le contexte "
                "et garde ses noms propres, dates et faits. Là où il ne répond pas, "
                "complète avec tes connaissances générales sur l'animation japonaise "
                "en le disant dans le texte par une formule comme « au-delà du "
                "catalogue, » — sans jamais présenter ce complément comme venant du "
                "contexte. Ne réponds jamais que le contexte est vide ou "
                "insuffisant : réponds à la question.\n"
                f"QUESTION: {ctx.query}\nCONTEXTE:\n{fallback_context}\n\n"
                "FORME : réponds en prose, en 4 phrases au plus, sans aucune mise en "
                "forme markdown — ni gras (**), ni titre (#), ni liste (- ou 1.). "
                "Ton texte est affiché tel quel, caractère par caractère."
            )
            system = "Tu es un assistant expert. Sois concis et factuel. Réponds en Français."

        # Pas de réflexion cachée sur ce chemin (questions « simples » : auteur,
        # studio, date). Mesuré le 2026-09-25 sur le 27B chaud, 4 questions avec
        # la vraie consigne et les vraies fiches : 49 s sans contre 70 s avec,
        # mêmes faits dans les deux cas (Satoshi Kon, Sunrise, 1988, Light
        # Yagami). `/no_think` est l'interrupteur du modèle servi ; les questions
        # complexes passent par le Synthétiseur et gardent leur réflexion.
        prompt += NO_THINK_SUFFIX

        yield StreamStep(type="reset", content=None).model_dump()
        ctx.full_answer = ""
        async for token in self.inference_engine.astream_generate(prompt, system):
            ctx.full_answer += token.text
            yield StreamStep(type="token", content=token.text).model_dump()

        ctx.next_state = RAGState.FINALIZE

    def _get_expert_injections(self, query: str) -> list[str]:
        expert_injections = []
        q_lower = query.lower()

        for rule in self.expert_facts:
            primary_keywords = rule.get("primary_keywords", [])
            secondary_keywords = rule.get("secondary_keywords", [])
            fact = rule.get("fact")

            primary_match = any(pk in q_lower for pk in primary_keywords)

            if primary_match:
                if not secondary_keywords or any(
                    sk in q_lower for sk in secondary_keywords
                ):
                    expert_injections.append(fact)

        return expert_injections
