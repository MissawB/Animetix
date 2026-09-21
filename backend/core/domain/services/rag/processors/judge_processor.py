import asyncio
import logging

from core.domain.entities.ai_schemas import (
    JudgeAction,
    RAGContext,
    RAGState,
    StreamStep,
)
from core.domain.services.rag.processors.base import StateProcessor
from core.utils.request_budget import remaining_seconds

logger = logging.getLogger("animetix.rag_workflow")

# Ce qu'un cycle « recherche + synthèse du 27B » coûte sur le L4 partagé,
# mesuré le 2026-09-20 (Ollama recharge le modèle autour de chaque appel) :
# 5 à 6 minutes. En dessous, relancer un cycle, c'est perdre la réponse déjà
# rédigée quand le délai de requête (900 s) tombera.
MIN_SECONDS_FOR_ANOTHER_CYCLE = 300.0


class JudgeProcessor(StateProcessor):
    def __init__(self, debate_manager):
        self.debate_manager = debate_manager

    async def aprocess(self, ctx: RAGContext, xai_collector=None):
        yield StreamStep(
            type="thought", content="[Swarm] Début du débat multi-agents..."
        ).model_dump()
        outcome = await asyncio.to_thread(
            self.debate_manager.conduct_debate,
            ctx.query,
            ctx.truth_path,
            ctx.full_answer,
            thinking_budget=ctx.thinking_budget,
            thinking_mode=ctx.thinking_mode,
            xai_collector=xai_collector,
        )
        ctx.debate_outcome = outcome
        if xai_collector:
            xai_collector.log_agent_thought(
                "ResponseJudge",
                f"Consensus : {outcome.consensus_action}. Raisonnement : {outcome.final_reasoning}",
            )

        yield StreamStep(
            type="thought",
            content=f"[Swarm] Consensus : {outcome.consensus_action}. Raisonnement : {outcome.final_reasoning}",
        ).model_dump()
        yield StreamStep(type="eval", content=outcome.model_dump()).model_dump()

        action = outcome.consensus_action
        wants_more = action in (
            JudgeAction.REWRITE,
            JudgeAction.RESEARCH_MORE,
            JudgeAction.REPLAN,
        )
        ctx.judge_cycles += 1
        answer_in_hand = bool((ctx.full_answer or "").strip())
        if (
            wants_more
            and answer_in_hand
            and ctx.max_judge_cycles is not None
            and ctx.judge_cycles >= ctx.max_judge_cycles
        ):
            # Tranché le 2026-09-21 : en direct, un seul cycle. Une question
            # « score 2 » coûte ici deux synthèses du 27B plus un débat (10 à
            # 15 min) et le second cycle n'a jamais montré de gain mesuré ;
            # le visiteur reçoit la première rédaction, et la pensée le dit.
            yield StreamStep(
                type="thought",
                content=(
                    f"[Judge] Le flux en direct s'arrête à "
                    f"{ctx.max_judge_cycles} cycle(s) : le Juge demandait "
                    f"{action.value}, la réponse est rendue telle quelle."
                ),
            ).model_dump()
            ctx.next_state = RAGState.FINALIZE
            return

        left = remaining_seconds()
        if (
            wants_more
            and left is not None
            and left < MIN_SECONDS_FOR_ANOTHER_CYCLE
            and (ctx.full_answer or "").strip()
        ):
            # Vu en prod le 2026-09-20 : Juge → RESEARCH_MORE → recherche →
            # seconde synthèse, coupé à 903 s, page vide — alors qu'une réponse
            # était rédigée depuis la 8e minute. Une réponse en main vaut mieux
            # qu'un cycle qui n'a pas le temps de finir.
            yield StreamStep(
                type="thought",
                content=(
                    f"[Judge] Plus assez de temps pour un nouveau cycle "
                    f"({left:.0f} s restantes) : réponse rendue telle quelle."
                ),
            ).model_dump()
            ctx.next_state = RAGState.FINALIZE
            return

        if ctx.iteration >= 10 and action == JudgeAction.REWRITE:
            yield StreamStep(
                type="thought",
                content="[Swarm] Seuil de correction atteint. Livraison de la meilleure réponse actuelle.",
            ).model_dump()
            ctx.next_state = RAGState.FINALIZE
            return

        if action == JudgeAction.APPROVE:
            ctx.next_state = RAGState.FINALIZE
        elif action == JudgeAction.REWRITE:
            ctx.correction_feedback = f"DÉFAUT DÉTECTÉ: {outcome.final_reasoning}. Corrige en restant fidèle au contexte."
            ctx.next_state = RAGState.SYNTHESIZE
        elif action == JudgeAction.RESEARCH_MORE:
            if len(ctx.truth_path) < 200 and not ctx.knowledge_acquired:
                yield StreamStep(
                    type="thought",
                    content="[Judge] Contexte local insuffisant. Bascule vers Librarian pour chercher des infos fraîches...",
                ).model_dump()
                ctx.next_state = RAGState.ACQUIRE_KNOWLEDGE
            else:
                ctx.next_state = RAGState.RESEARCH
        elif action == JudgeAction.REPLAN:
            ctx.next_state = RAGState.PLAN
        else:
            ctx.next_state = RAGState.FINALIZE
