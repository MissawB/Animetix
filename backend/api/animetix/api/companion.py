import logging

from dependency_injector.wiring import Provide, inject
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from animetix.api.long_call import long_call  # noqa: E402
from animetix.api.throttles import scoped_on_top_of_defaults

from ..containers import Container

logger = logging.getLogger("animetix.companion")


class CompanionInteractView(APIView):
    """
    API view for interacting with AI Companions.
    Manages session memory and user quotas.
    """

    permission_classes = [permissions.IsAuthenticated]
    # Un appel d'inférence par TOUR (20+ par partie) : `gpu` couperait une
    # partie, `llm_turn` (180/h) coupe un script. AJOUTÉ aux défauts.
    # Arbitrage par route du 2026-09-11, garde `test_throttles.py`.
    throttle_scope = "llm_turn"
    throttle_classes = scoped_on_top_of_defaults()

    @inject
    def __init__(
        self,
        companion_service=Provide[Container.core.companion_service],
        guardrail_service=Provide[Container.core.guardrail_service],
        usage_port=Provide[Container.infrastructure.usage_port],
        **kwargs,
    ):
        super().__init__(**kwargs)
        self.companion_service = companion_service
        self.guardrail_service = guardrail_service
        self.usage_port = usage_port

    # Un tour au 27B prend jusqu'à 200 s au réveil du brain (prod, 2026-10-01) :
    # au-delà des 125 s du Worker Cloudflare, le visiteur voyait « Erreur 524 ».
    # L'historique vit dans la session : voir `long_call_uses_session`.
    long_call_uses_session = True

    @long_call
    def post(self, request):
        companion_service = self.companion_service
        guardrail_service = self.guardrail_service
        usage_port = self.usage_port

        mentor_id = request.data.get("mentor_id")
        user_message = request.data.get("user_message")
        context_url = request.data.get("context_url", "")
        custom_persona = request.data.get("custom_persona")

        if not mentor_id or not user_message:
            return Response(
                {"error": "mentor_id and user_message are required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # 1. Input Guardrail (Anti-Jailbreak, Moderation)
        guard_input = guardrail_service.validate_input(user_message)
        if not guard_input.get("is_safe", True):
            return Response(
                {"error": guard_input.get("reason", "Inappropriate content detected.")},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Déduction des Bx (5 Bx pour une interaction Chat)
        from core.domain.services.berrix_economy import FEATURE_BX_COSTS  # noqa: E402

        from animetix.api.billing import deduct_berrix  # noqa: E402

        deduct_berrix(
            request.user,
            FEATURE_BX_COSTS["companion"],
            f"Interaction Compagnon: {mentor_id}",
        )

        # Retrieve history from session
        history = request.session.get("companion_history", [])

        try:
            # Generate response
            response_text = companion_service.generate_response(
                mentor_id=mentor_id,
                user_msg=user_message,
                context=context_url,
                history=history,
                user_id=request.user.id,
                custom_persona=custom_persona,
            )

            # 2. Output Guardrail (Fact-checking, Hallucination)
            guard_output = guardrail_service.validate_output(
                response_text, context=context_url, query=user_message
            )

            if not guard_output.get("is_safe", True):
                if guard_output.get("action") == "mask":
                    response_text = guard_output.get("warning", response_text)
                else:
                    return Response(
                        {
                            "error": guard_output.get(
                                "reason", "Output blocked by security filters."
                            )
                        },
                        status=status.HTTP_400_BAD_REQUEST,
                    )

            # Update history
            history.append({"role": "user", "content": user_message})
            history.append({"role": "assistant", "content": response_text})

            # Persist turns evicted from the 5-turn window into long-term memory,
            # then keep only the last 5.
            if len(history) > 5:
                evicted = history[:-5]
                companion_service.remember(request.user.id, evicted)
                history = history[-5:]

            request.session["companion_history"] = history

            # Log Usage (Estimating tokens or using units)
            usage_port.log_usage(
                engine=mentor_id,
                input_tokens=len(user_message) // 4,
                output_tokens=len(response_text) // 4,
                user_id=request.user.id,
            )

            return Response({"response": response_text, "history": history})

        except ValueError as e:
            return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)
        except Exception:
            logger.exception("Error in companion chat")
            return Response(
                {"error": "Internal server error"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )
