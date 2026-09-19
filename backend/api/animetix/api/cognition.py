import logging

from rest_framework import permissions, status
from rest_framework.views import APIView

logger = logging.getLogger("animetix.api.cognition")
from core.domain.entities.exceptions import InfrastructureError  # noqa: E402
from core.domain.entities.personalization import ARCHETYPE_VISUAL_MAP  # noqa: E402
from core.domain.services.archetype_drift_service import score_of  # noqa: E402
from core.domain.services.berrix_economy import FEATURE_BX_COSTS  # noqa: E402
from core.utils.request_budget import request_budget  # noqa: E402
from dependency_injector.wiring import Provide, inject  # noqa: E402
from rest_framework.response import Response  # noqa: E402

from animetix.api.billing import deduct_berrix, ensure_berrix  # noqa: E402
from animetix.api.engine_errors import engine_unavailable  # noqa: E402
from animetix.api.long_call import long_call  # noqa: E402
from animetix.api.throttles import scoped_on_top_of_defaults  # noqa: E402

from ..containers import Container  # noqa: E402
from ..models import AIFeedback  # noqa: E402
from ..serializers import (  # noqa: E402
    AIDebateSerializer,
    CFRStrategySerializer,
    CounterfactualSerializer,
    CoveOracleSerializer,
)


class ArchetypeNexusView(APIView):
    """Votre aura : ce que le site retient de vous, et comment.

    L'archétype est un comptage de mots dans ce que l'utilisateur fait
    (`ArchetypeDriftService.tally`) ; il pilote l'aura des cartes. La vue
    rend ce comptage tel quel, le mode (auto ou choisi à la main) et les
    signaux de retour bruts. Les anciennes « affinités » (0,85 / 0,42), la
    « cohérence » (0,92) et la courbe d'évolution étaient des constantes ;
    les « règles » Z3, des affectations de variables sur des retours qu'aucune
    interface n'envoie. Rien de cela n'est plus servi, ni écrit en base.
    """

    permission_classes = [permissions.IsAuthenticated]

    @inject
    def __init__(
        self,
        drift_service=Provide[Container.core.archetype_drift_service],
        feedback_port=Provide[Container.persistence.feedback_adapter],
        **kwargs,
    ):
        super().__init__(**kwargs)
        self.drift_service = drift_service
        self.feedback_port = feedback_port

    def get(self, request):
        user = request.user
        profile = getattr(user, "profile", None)
        settings = (
            (getattr(profile, "personalization_settings", None) or {})
            if profile
            else {}
        )

        config = self.drift_service.calculate_drift(user.id, settings)
        tally = [
            {"archetype": arch, **counts, "score": score_of(counts)}
            for arch, counts in self.drift_service.tally(user.id).items()
            if any(counts.values())
        ]
        tally.sort(key=lambda row: (-row["score"], row["archetype"]))

        signals = [
            {
                "id": fb.get("id"),
                "context": fb.get("input_context", ""),
                "is_positive": fb.get("is_positive", True),
                "is_ignored": fb.get("is_ignored", False),
                "created_at": fb.get("created_at"),
            }
            for fb in self.feedback_port.get_user_feedback(user.id, limit=50)
        ]

        return Response(
            {
                "archetype": {
                    "id": config.archetype_id,
                    "accent": config.primary_accent,
                    "aura_type": config.aura_type,
                    "intensity": config.aura_intensity,
                    "font_vibe": config.font_vibe,
                },
                "mode": settings.get("mode", "auto"),
                "manual_archetype": settings.get("manual_archetype"),
                "tally": tally,
                "signals": signals,
                "archetypes": list(ARCHETYPE_VISUAL_MAP),
            }
        )


class AIDebateArenaView(APIView):
    """
    Interface pour orchestrer des débats entre agents IA sur des thématiques de lore.
    Utilise le SelfPlayDebateService.
    """

    permission_classes = [permissions.IsAuthenticated]
    # Génération lourde, une par action : plafond `gpu` (30/h) AJOUTÉ aux
    # défauts. Arbitrage par route du 2026-09-11, garde `test_throttles.py`.
    throttle_scope = "gpu"
    throttle_classes = scoped_on_top_of_defaults()

    @inject
    def __init__(
        self,
        debate_service=Provide[Container.core.self_play_debate_service],
        **kwargs,
    ):
        super().__init__(**kwargs)
        self.debate_service = debate_service

    @long_call
    def post(self, request):
        serializer = AIDebateSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        debate_service = self.debate_service

        # Contrôle AVANT (lecture seule), débit APRÈS le travail — la convention
        # des labs, commentée dans `MangaCleanLabView`. Le commentaire précédent
        # (« Before the try so a 402 isn't swallowed into a 500 ») était juste
        # sur la PROPAGATION et sans rapport avec l'ORDRE : `ensure_berrix` lève
        # 402 sans rien écrire et reste hors du `try`, donc la propagation est
        # conservée. Ce qui change, c'est qu'un débat qui échoue — le brain GPU
        # dort par défaut — ne se facture plus.
        cout = FEATURE_BX_COSTS["ai_debate"]
        ensure_berrix(request.user, cout)

        # La page envoie `media_title`, le service attend `target_media` : le
        # `**validated_data` d'avant faisait 500 sur CHAQUE débat en prod
        # (mesuré le 2026-09-18) sans qu'un test le voie, le service étant mocké.
        donnees = serializer.validated_data
        try:
            with request_budget() as budget:
                record = debate_service.run_debate(
                    target_media=donnees["media_title"], topic=donnees["topic"]
                )
        except InfrastructureError as exc:
            logger.warning("Débat sans moteur : %s", exc)
            return engine_unavailable(
                exc,
                code="debate_unavailable",
                message="Les agents du débat n'ont pas répondu. Rien n'a été débité.",
                budget_s=budget,
            )
        except Exception:
            logger.exception("Error in self-play debate")
            return Response({"error": "Internal server error"}, status=500)

        deduct_berrix(request.user, cout, "Debate Arena (IA)")
        return Response(record)


class NeuroMemoryManagementView(APIView):
    """
    Gestion fine des règles logiques déduites (Neuro-Symbolique).
    Permet à l'utilisateur de révoquer ce que l'IA a 'compris'.
    """

    permission_classes = [permissions.IsAuthenticated]

    @inject
    def __init__(
        self,
        profiler=Provide[Container.core.neuro_symbolic_user_profiler],
        feedback_port=Provide[Container.persistence.feedback_adapter],
        **kwargs,
    ):
        super().__init__(**kwargs)
        self.profiler = profiler
        self.feedback_port = feedback_port

    def get(self, request):
        profiler = self.profiler
        feedback_port = self.feedback_port
        user_id = request.user.id
        feedbacks = feedback_port.get_user_feedback(user_id, limit=100)

        # On passe les dictionnaires de feedbacks (incluant is_ignored et weight) au profileur
        rules = profiler.deduce_preference_rules(feedbacks)

        return Response(
            {
                "status": "success",
                "deduced_rules": [
                    {
                        "id": i,
                        "rule": r,
                        "confidence": 0.95,
                        "source": "Z3 Theorem Prover",
                    }
                    for i, r in enumerate(rules)
                ],
                "signals": feedbacks,  # On renvoie les signaux bruts pour gestion granulaire
                "total_signals": len(feedbacks),
            }
        )

    def post(self, request):
        """Révoquer une règle ou réinitialiser le profil logique."""
        action = request.data.get("action")
        feedback_id = request.data.get("feedback_id")

        if action == "reset":
            # Simulation d'un reset : on ignore tous les feedbacks de l'utilisateur
            AIFeedback.objects.filter(user=request.user).update(is_ignored=True)
            return Response(
                {"status": "success", "message": "Neuro-Symbolic profile reset."}
            )

        if action == "revoke":
            if not feedback_id:
                return Response({"error": "feedback_id is required"}, status=400)
            AIFeedback.objects.filter(id=feedback_id, user=request.user).update(
                is_ignored=True
            )
            return Response({"status": "success", "message": "Signal revoked."})

        if action == "restore":
            if not feedback_id:
                return Response({"error": "feedback_id is required"}, status=400)
            AIFeedback.objects.filter(id=feedback_id, user=request.user).update(
                is_ignored=True
            )  # Wait, restore should set False
            AIFeedback.objects.filter(id=feedback_id, user=request.user).update(
                is_ignored=False
            )
            return Response({"status": "success", "message": "Signal restored."})

        if action == "update_weight":
            weight = request.data.get("weight")
            if not feedback_id or weight is None:
                return Response(
                    {"error": "feedback_id and weight are required"}, status=400
                )
            AIFeedback.objects.filter(id=feedback_id, user=request.user).update(
                weight=weight
            )
            return Response({"status": "success", "message": "Weight updated."})

        return Response({"error": "Invalid action"}, status=400)


class CounterfactualSimulatorView(APIView):
    """
    Simulateur de timelines alternatives pour une conversation donnée.
    """

    permission_classes = [permissions.IsAuthenticated]
    # Génération lourde, une par action : plafond `gpu` (30/h) AJOUTÉ aux
    # défauts. Arbitrage par route du 2026-09-11, garde `test_throttles.py`.
    throttle_scope = "gpu"
    throttle_classes = scoped_on_top_of_defaults()

    @inject
    def __init__(
        self,
        simulator=Provide[Container.core.counterfactual_simulator],
        **kwargs,
    ):
        super().__init__(**kwargs)
        self.simulator = simulator

    @long_call
    def post(self, request):
        serializer = CounterfactualSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        simulator = self.simulator

        # Contrôle AVANT, débit APRÈS : ce lab débitait avant le travail et
        # rendait 200 avec « Réponse alternative simulée » quand le 27B ne
        # répondait pas — 10 Bx partis pour un 504 en prod le 2026-09-18.
        cout = FEATURE_BX_COSTS["counterfactual"]
        ensure_berrix(request.user, cout)

        try:
            with request_budget() as budget:
                result = simulator.simulate_counterfactual_path(
                    actual_dialogue=serializer.validated_data["actual_context"],
                    what_if_query=serializer.validated_data["what_if"],
                )
        except InfrastructureError as exc:
            logger.warning("Contrefactuel sans moteur : %s", exc)
            return engine_unavailable(
                exc,
                code="counterfactual_unavailable",
                message="Le simulateur n'a pas répondu. Rien n'a été débité.",
                budget_s=budget,
            )
        except Exception:
            logger.exception("Error in counterfactual simulation")
            return Response({"error": "Internal server error"}, status=500)

        deduct_berrix(request.user, cout, "Counterfactual Simulator (IA)")
        return Response(result)


class CoveOracleView(APIView):
    """
    Interface pour visualiser le processus Chain-of-Verification (CoVe).
    Réduit les hallucinations en décomposant et vérifiant les assertions.
    """

    permission_classes = [permissions.IsAuthenticated]
    # Génération lourde, une par action : plafond `gpu` (30/h) AJOUTÉ aux
    # défauts. Arbitrage par route du 2026-09-11, garde `test_throttles.py`.
    throttle_scope = "gpu"
    throttle_classes = scoped_on_top_of_defaults()

    @inject
    def __init__(
        self,
        cove_service=Provide[Container.core.cove_oracle_service],
        **kwargs,
    ):
        super().__init__(**kwargs)
        self.cove_service = cove_service

    def post(self, request):
        serializer = CoveOracleSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        cove_service = self.cove_service

        # Même correction que `AIDebateArenaView` ci-dessus, même raison.
        cout = FEATURE_BX_COSTS["cove_oracle"]
        ensure_berrix(request.user, cout)

        try:
            trace = cove_service.trace_verification(**serializer.validated_data)
        except Exception:
            logger.exception("CoVe Error")
            return Response({"error": "Internal server error"}, status=500)

        deduct_berrix(request.user, cout, "CoVe Oracle (IA)")
        return Response(trace)


class CFRStrategyLabView(APIView):
    """
    Interface pour visualiser la convergence du solveur CFR (Counterfactual Regret Minimization).
    Simule la résolution de dilemmes stratégiques pour Akinetix.

    Lab pédagogique CPU pur (aucun LLM/GPU, aucun coût en Bx, itérations bornées
    à 1000 côté serializer) : ouvert à tous comme les autres labs de démonstration.
    Le throttle anonyme est désactivé pour ne pas 429 le bouton en pleine session.
    """

    permission_classes = [permissions.AllowAny]
    throttle_classes: list = []

    @inject
    def __init__(
        self,
        cfr_solver=Provide[Container.core.cfr_game_solver],
        **kwargs,
    ):
        super().__init__(**kwargs)
        self.cfr_solver = cfr_solver

    # Jeu de devinettes par défaut (façon Akinetix) : le solveur a besoin d'un
    # jeu de questions, que le frontend n'envoie pas — sans lui, solve_with_history
    # lançait un 500 (« missing argument 'questions' ») à chaque clic.
    DEFAULT_QUESTIONS = [
        "Le personnage est-il un homme ?",
        "Vient-il d'un shonen ?",
        "A-t-il des pouvoirs surnaturels ?",
        "Est-il le protagoniste principal ?",
    ]

    def post(self, request):
        serializer = CFRStrategySerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        data = serializer.validated_data
        questions = data.get("questions") or self.DEFAULT_QUESTIONS

        try:
            result = self.cfr_solver.solve_with_history(
                questions=questions, iterations=data.get("iterations", 100)
            )
            return Response(result)
        except Exception:
            logger.exception("CFR Simulation Error")
            return Response({"error": "Internal server error"}, status=500)
