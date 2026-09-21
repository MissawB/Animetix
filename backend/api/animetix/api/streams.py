import json

from asgiref.sync import sync_to_async
from dependency_injector.wiring import Provide, inject
from django.http import HttpResponse, JsonResponse, StreamingHttpResponse
from django.views import View

from animetix.api.dependencies import get_session_service
from animetix.api.sse import astream_user, check_rate_limit, sse_stream_response

from ..containers import Container
from ..forms import ToTStreamForm


async def _charge_bx_or_402(request, feature_key, label):
    """Deduct Berrix for a GPU-backed stream.

    Every GPU feature must consume Bx, so anonymous users (who can't be billed)
    are rejected: ``deduct_berrix`` raises for them. Returns a ``JsonResponse``
    with HTTP 402 on any failure (not logged in / insufficient balance), or
    ``None`` when the charge succeeded and the stream may proceed.
    """
    from core.domain.services.berrix_economy import FEATURE_BX_COSTS

    from animetix.api.billing import deduct_berrix

    user = await astream_user(request)
    try:
        await sync_to_async(deduct_berrix)(user, FEATURE_BX_COSTS[feature_key], label)
    except Exception as e:
        return JsonResponse({"error": str(e)}, status=402)
    return None


async def _ensure_bx_or_402(request, feature_key):
    """Le contrôle du solde, sans écriture ; 402 si l'utilisateur ne peut pas payer."""
    from core.domain.services.berrix_economy import FEATURE_BX_COSTS

    from animetix.api.billing import ensure_berrix

    user = await astream_user(request)
    try:
        await sync_to_async(ensure_berrix)(user, FEATURE_BX_COSTS[feature_key])
    except Exception as e:
        return JsonResponse({"error": str(e)}, status=402)
    return None


async def _billed_after_final_answer(events, user, feature_key, label):
    """Fait suivre les événements sous le budget de l'appel long, et ne débite
    qu'à l'arrivée du `final_answer`. Une coupure, un budget épuisé ou un
    moteur en panne (levés par le service, rendus en `{'type': 'error'}` par
    `sse_stream_response`) ne coûtent rien."""
    from core.domain.services.berrix_economy import FEATURE_BX_COSTS
    from core.utils.request_budget import request_budget

    from animetix.api.billing import deduct_berrix
    from animetix.api.long_call import long_call_budget_s

    with request_budget(long_call_budget_s()):
        async for event in events:
            if event.get("type") == "final_answer":
                await sync_to_async(deduct_berrix)(
                    user, FEATURE_BX_COSTS[feature_key], label
                )
            yield event


async def _billed_at_first_token(events, user, feature_key, label):
    """Débite au premier `token` (une réponse commence), jamais avant.

    Vu en prod le 2026-09-19 : le brain chargeait encore son 27B, le Planner
    puis le repli ont échoué, l'orchestrateur a rendu deux pensées
    « [Recovery] … » et aucun jeton — et le visiteur avait payé 6 Bx à l'entrée
    pour une page vide. Un flux qui se termine sans réponse ne coûte rien et se
    termine par un `error` qui le dit, avec la dernière raison de récupération.
    """
    from core.domain.services.berrix_economy import FEATURE_BX_COSTS
    from core.utils.request_budget import request_budget

    from animetix.api.billing import deduct_berrix
    from animetix.api.long_call import long_call_budget_s

    billed = False
    last_recovery = None
    # Sous le budget de l'appel long (840 s < 900 s du service) : le Juge lit
    # le temps restant et livre la réponse en main plutôt que de relancer un
    # cycle que le délai de requête couperait.
    with request_budget(long_call_budget_s()):
        async for event in events:
            kind = event.get("type")
            if kind == "token" and not billed:
                billed = True
                await sync_to_async(deduct_berrix)(
                    user, FEATURE_BX_COSTS[feature_key], label
                )
            elif kind == "thought" and "[Recovery]" in str(event.get("content", "")):
                last_recovery = str(event["content"])
            yield event
    if not billed:
        reason = (
            last_recovery.split(":", 1)[-1].strip()
            if last_recovery and ":" in last_recovery
            else "le moteur IA n'a rendu aucune réponse"
        )
        yield {
            "type": "error",
            "content": f"Aucune réponse : {reason}. Rien n'a été débité, réessaie dans une minute.",
        }


class EmojiStreamView(View):
    """Async SSE: streams emoji generation events for the UI."""

    @inject
    def __init__(
        self,
        catalog_service=Provide[Container.core.catalog_service],
        emoji_service=Provide[Container.core.emoji_service],
        **kwargs,
    ):
        super().__init__(**kwargs)
        self.catalog_service = catalog_service
        self.emoji_service = emoji_service

    async def get(self, request):
        await check_rate_limit(request, "animetix.api.streams.EmojiStreamView")
        secret = request.GET.get("secret")
        if not secret:
            return HttpResponse(status=400)
        charge = await _charge_bx_or_402(request, "emoji_stream", "Indice Emoji (IA)")
        if charge:
            return charge
        session = await sync_to_async(get_session_service)(request)
        media_type = await sync_to_async(session.get_current_mode)()
        data = await sync_to_async(self.catalog_service.load_data)(media_type)
        description = data["title_to_full_data"][secret].get("description", "")
        return sse_stream_response(
            self.emoji_service.agenerate_emojis_stream(media_type, secret, description)
        )


class ParadoxStreamView(View):
    """Async SSE: streams paradox logic generation events."""

    @inject
    def __init__(
        self,
        catalog_service=Provide[Container.core.catalog_service],
        paradox_service=Provide[Container.core.paradox_service],
        **kwargs,
    ):
        super().__init__(**kwargs)
        self.catalog_service = catalog_service
        self.paradox_service = paradox_service

    async def get(self, request):
        await check_rate_limit(request, "animetix.api.streams.ParadoxStreamView")
        t1, t2, intruder = (
            request.GET.get("t1"),
            request.GET.get("t2"),
            request.GET.get("intruder"),
        )
        if not all([t1, t2, intruder]):
            return HttpResponse(status=400)
        charge = await _charge_bx_or_402(request, "paradox", "Paradoxe — génération IA")
        if charge:
            return charge
        session = await sync_to_async(get_session_service)(request)
        media_type = await sync_to_async(session.get_current_mode)()
        data = await sync_to_async(self.catalog_service.load_data)(media_type)
        item_a = data["title_to_full_data"][t1]
        item_b = data["title_to_full_data"][t2]
        item_i = data["title_to_full_data"][intruder]
        language = await sync_to_async(session.get)("language", "Français")

        async def _events():
            async for event in self.paradox_service.agenerate_logic_stream(
                media_type, item_a, item_b, item_i, language
            ):
                if event["type"] == "result":
                    event["content"] = {
                        "reasoning": event["content"].reasoning,
                        "scenario": event["content"].scenario,
                    }
                yield event

        return sse_stream_response(_events())


class AgenticRAGStreamView(View):
    """Async SSE: streams agentic RAG planning and solving events."""

    @inject
    def __init__(
        self,
        agentic_rag=Provide[Container.agentic.agentic_rag],
        **kwargs,
    ):
        super().__init__(**kwargs)
        self.agentic_rag = agentic_rag

    async def get(self, request):
        await check_rate_limit(request, "animetix.api.streams.AgenticRAGStreamView")
        query = request.GET.get("q", "")
        if not query:
            return JsonResponse({"error": "No query provided"}, status=400)

        session = await sync_to_async(get_session_service)(request)
        media_type = (
            request.GET.get("media_type")
            or await sync_to_async(session.get_current_mode)()
        )

        lang_param = request.GET.get("lang")
        if lang_param:
            language = (
                "English"
                if ("en" in lang_param.lower() or "eng" in lang_param.lower())
                else "Français"
            )
        else:
            language = await sync_to_async(session.get)("language", "Français")

        # GPU feature → Bx (anonymous users are rejected) : solde contrôlé à
        # l'entrée, débit au premier jeton de réponse (`_billed_at_first_token`).
        refusal = await _ensure_bx_or_402(request, "agentic_rag")
        if refusal:
            return refusal

        user = await astream_user(request)
        user_id = str(user.id) if user.is_authenticated else None
        return sse_stream_response(
            _billed_at_first_token(
                self.agentic_rag.aplan_and_solve_stream(
                    query,
                    media_type,
                    user_id=user_id,
                    language=language,
                    # Tranché le 2026-09-21 : en direct, un seul cycle Juge. Un
                    # cycle (recherche + synthèse du 27B) coûte 5 à 6 min sur
                    # ce L4 ; le second n'a jamais montré de gain mesuré et
                    # portait la réponse au-delà de ce qu'un visiteur attend.
                    max_judge_cycles=1,
                ),
                user,
                "agentic_rag",
                "Agentic RAG / Chatbot",
            )
        )


class AniminatorStreamView(View):
    """Async SSE: streams the Oracle's response and updates game state in session."""

    @inject
    def __init__(
        self,
        animinator_service=Provide[Container.core.animinator_service],
        **kwargs,
    ):
        super().__init__(**kwargs)
        self.animinator_service = animinator_service

    async def get(self, request):
        await check_rate_limit(request, "animetix.api.streams.AniminatorStreamView")

        session = await sync_to_async(get_session_service)(request)
        media_type = await sync_to_async(session.get)("media_type", "Anime")
        secret = await sync_to_async(session.get)("animinator_secret")
        question = request.GET.get("q")
        if not secret or not question:
            return HttpResponse(status=400)
        charge = await _charge_bx_or_402(
            request, "animinator", "Animinator — Oracle IA"
        )
        if charge:
            return charge

        async def event_stream():
            full_response = ""
            try:
                async for token in self.animinator_service.aask_oracle_stream(
                    media_type, secret, question
                ):
                    full_response += token.text
                    yield f"data: {json.dumps({'type': 'token', 'content': token.text})}\n\n"

                chat = await sync_to_async(session.get)("animinator_chat", [])
                chat.append({"q": question, "a": full_response})
                await sync_to_async(session.set)("animinator_chat", chat)

                q_left = (
                    await sync_to_async(session.get)("animinator_questions_left", 20)
                ) - 1
                await sync_to_async(session.set)(
                    "animinator_questions_left", max(0, q_left)
                )

                if q_left <= 0:
                    await sync_to_async(session.set)("animinator_game_over", True)
                    from ..models import GameplaySession  # noqa: E402

                    await sync_to_async(GameplaySession.objects.create)(
                        game_mode="animinator",
                        media_type=media_type,
                        target_item=secret,
                        history=chat,
                        was_won=False,
                    )
                yield f"data: {json.dumps({'type': 'done', 'questions_left': q_left})}\n\n"
            except Exception as e:
                yield f"data: {json.dumps({'type': 'error', 'content': str(e)})}\n\n"

        response = StreamingHttpResponse(
            event_stream(), content_type="text/event-stream"
        )
        response["Cache-Control"] = "no-cache"
        return response


class ToTStreamView(View):
    """Async SSE: streams Tree-of-Thoughts search node/answer events."""

    @inject
    def __init__(
        self,
        tot_service=Provide[Container.core.tree_of_thoughts_service],
        **kwargs,
    ):
        super().__init__(**kwargs)
        self.tot_service = tot_service

    async def get(self, request):
        await check_rate_limit(request, "animetix.api.streams.ToTStreamView")
        form = ToTStreamForm(request.GET)
        if not form.is_valid():
            return JsonResponse({"error": form.errors}, status=400)
        query = form.cleaned_data["q"]
        breadth = form.cleaned_data.get("breadth") or 2
        depth = form.cleaned_data.get("depth") or 2
        # Contrôle AVANT, débit APRÈS le `final_answer` — comme les vues des
        # labs. Ce flux débitait avant de commencer (mesuré le 2026-09-19) :
        # une quinzaine d'appels au 27B coupés en route restaient facturés.
        refusal = await _ensure_bx_or_402(request, "tree_of_thoughts")
        if refusal:
            return refusal
        user = await astream_user(request)
        return sse_stream_response(
            _billed_after_final_answer(
                self.tot_service.asolve_with_tree_of_thoughts_stream(
                    query=query, breadth=breadth, depth=depth
                ),
                user,
                "tree_of_thoughts",
                "Tree-of-Thoughts (IA)",
            )
        )
