import asyncio
import logging

from core.domain.entities.ai_schemas import RAGContext, RAGState, StreamStep
from core.domain.services.rag.processors.base import StateProcessor

logger = logging.getLogger("animetix.rag_workflow")


def _partial_tag_suffix(text: str, tag: str) -> int:
    """Longueur du plus long suffixe de `text` qui commence `tag` sans le
    finir — ce qu'il faut retenir en attendant le jeton suivant."""
    for n in range(min(len(text), len(tag) - 1), 0, -1):
        if tag.startswith(text[-n:]):
            return n
    return 0


class SynthesizeProcessor(StateProcessor):
    def __init__(self, synthesizer, xai_service):
        self.synthesizer = synthesizer
        self.xai_service = xai_service

    async def aprocess(self, ctx: RAGContext, xai_collector=None):
        """Synthèse streaming native + mesure de confiance off-loop."""

        if ctx.correction_feedback:
            yield StreamStep(
                type="thought", content="[Synthesizer] Tentative d'auto-correction..."
            ).model_dump()
        else:
            yield StreamStep(
                type="thought",
                content="[Synthesizer] Rédaction de la réponse expert...",
            ).model_dump()

        # Le front concatène les `token` : une nouvelle rédaction (Librarian,
        # correction du Juge) doit remplacer la précédente, pas s'y coller.
        yield StreamStep(type="reset", content=None).model_dump()
        ctx.full_answer = ""
        in_thought = False
        token_count = 0
        thought_text = ""  # ce que le modèle a écrit DANS la balise
        buffer = ""

        async for token in self.synthesizer.asynthesize_stream(
            ctx.query,
            ctx.truth_path,
            thinking_budget=ctx.thinking_budget,
            thinking_mode=ctx.thinking_mode,
            use_slm=ctx.use_slm,
            correction_feedback=ctx.correction_feedback,
            language=ctx.language,
            xai_collector=xai_collector,
        ):
            token_count += 1
            # Les balises arrivent coupées en plusieurs jetons (vu en prod le
            # 2026-09-20 : « </ », « thought », « > ») : on les cherche dans un
            # tampon, et on retient la fin du tampon qui pourrait être le début
            # d'une balise jusqu'au jeton suivant.
            buffer += token.text
            while True:
                tag = "</thought>" if in_thought else "<thought>"
                cut = buffer.find(tag)
                if cut == -1:
                    hold = _partial_tag_suffix(buffer, tag)
                    emit, buffer = (
                        buffer[: len(buffer) - hold],
                        buffer[len(buffer) - hold :],
                    )
                    if emit:
                        if in_thought:
                            thought_text += emit
                            if not (
                                ctx.thinking_budget > 0
                                and token_count > ctx.thinking_budget
                            ):
                                yield StreamStep(
                                    type="thought", content=emit
                                ).model_dump()
                        else:
                            ctx.full_answer += emit
                            yield StreamStep(type="token", content=emit).model_dump()
                    break
                emit, buffer = buffer[:cut], buffer[cut + len(tag) :]
                if emit:
                    if in_thought:
                        thought_text += emit
                        yield StreamStep(type="thought", content=emit).model_dump()
                    else:
                        ctx.full_answer += emit
                        yield StreamStep(type="token", content=emit).model_dump()
                in_thought = not in_thought

        if buffer:  # une fin de balise jamais complétée : c'est du texte
            if in_thought:
                thought_text += buffer
            else:
                ctx.full_answer += buffer
                yield StreamStep(type="token", content=buffer).model_dump()

        # Vu en prod le 2026-09-20 (score 2 → thinking_mode) : le modèle a mis
        # toute sa réponse DANS la balise, rien après — page vide. Ce qu'il a
        # écrit vaut mieux que rien : à défaut de texte hors balise, le contenu
        # de la balise devient la réponse.
        if not ctx.full_answer.strip() and thought_text.strip():
            ctx.full_answer = thought_text.strip()
            yield StreamStep(type="token", content=ctx.full_answer).model_dump()

        if not ctx.knowledge_acquired:
            res = await asyncio.to_thread(
                self.xai_service.measure_confidence, ctx.query, ctx.full_answer
            )
            confidence = (
                res.get("confidence_score", 1.0)
                if isinstance(res, dict)
                else float(res)
            )
            # Le flux ne porte aucun logprob : `measure_confidence` rend alors
            # son repli « 0,0 / default_fallback ». Vu en prod le 2026-09-19 :
            # ce zéro envoyait CHAQUE requête complexe au Librarian puis à une
            # seconde synthèse. « Non mesuré » n'est pas « 0 » ; sans mesure,
            # le Juge tranche.
            measured = not (
                isinstance(res, dict) and res.get("method") == "default_fallback"
            )
            if measured and confidence < 0.6:
                yield StreamStep(
                    type="thought",
                    content=f"[Uncertainty] Basse confiance détectée ({confidence:.2f}). Déclenchement du Librarian...",
                ).model_dump()
                ctx.knowledge_acquired = True
                ctx.next_state = RAGState.ACQUIRE_KNOWLEDGE
                return

        ctx.next_state = RAGState.JUDGE
