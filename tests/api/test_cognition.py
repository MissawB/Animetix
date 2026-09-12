from contextlib import contextmanager
from unittest.mock import MagicMock, patch

from animetix.api.cognition import (
    AIDebateArenaView,
    ArchetypeNexusView,
    NeuroMemoryManagementView,
)
from animetix.containers import get_container
from django.test import RequestFactory

container = get_container()


@contextmanager
def _override(**services):
    """Override core/persistence providers by name, reset on exit (provider-level)."""
    providers_map = {
        "drift_service": container.core.archetype_drift_service,
        "profiler": container.core.neuro_symbolic_user_profiler,
        "feedback_port": container.persistence.feedback_adapter,
        "debate_service": container.core.self_play_debate_service,
    }
    touched = []
    try:
        for name, mock in services.items():
            provider = providers_map[name]
            provider.override(mock)
            touched.append(provider)
        yield
    finally:
        for provider in touched:
            provider.reset_last_overriding()


def test_archetype_nexus_view_unauthenticated():
    factory = RequestFactory()
    request = factory.get("/api/v1/cognition/archetype-nexus/")
    with _override(
        drift_service=MagicMock(), profiler=MagicMock(), feedback_port=MagicMock()
    ):
        view = ArchetypeNexusView.as_view()
        response = view(request)
    assert response.status_code in [401, 403]


def test_archetype_nexus_view_authenticated():
    """Votre aura rend l'archétype, le comptage par source et les signaux
    bruts — plus de règles Z3, de statistiques constantes ni d'instantané."""
    factory = RequestFactory()
    request = factory.get("/api/v1/cognition/archetype-nexus/")
    user = MagicMock()
    user.id = 1
    user.is_authenticated = True
    user.profile.personalization_settings = {"mode": "auto"}
    request.user = user

    drift_service = MagicMock()
    drift_service.calculate_drift.return_value = MagicMock(
        archetype_id="cyberpunk",
        primary_accent="#00FFFF",
        aura_type="electric",
        aura_intensity=0.75,
        font_vibe="default",
    )
    drift_service.tally.return_value = {
        "cyberpunk": {"feedback": 0, "games": 0, "fusions": 3, "memories": 0},
        "shonen": {"feedback": 1, "games": 0, "fusions": 0, "memories": 1},
        "mecha": {"feedback": 0, "games": 0, "fusions": 0, "memories": 0},
    }
    feedback_port = MagicMock()
    feedback_port.get_user_feedback.return_value = [
        {
            "id": 7,
            "input_context": "test",
            "is_positive": True,
            "is_ignored": False,
            "created_at": "2026-09-12",
        }
    ]

    with _override(drift_service=drift_service, feedback_port=feedback_port):
        with patch.object(ArchetypeNexusView, "permission_classes", []):
            from rest_framework.test import force_authenticate  # noqa: E402

            view = ArchetypeNexusView.as_view()
            force_authenticate(request, user=user)
            response = view(request)

    assert response.status_code == 200
    assert response.data["archetype"]["id"] == "cyberpunk"
    assert response.data["mode"] == "auto"
    # Trié par score ; un archétype sans mention n'apparaît pas.
    assert [(r["archetype"], r["score"]) for r in response.data["tally"]] == [
        ("cyberpunk", 3.0),
        ("shonen", 2.5),
    ]
    assert response.data["signals"] == [
        {
            "id": 7,
            "context": "test",
            "is_positive": True,
            "is_ignored": False,
            "created_at": "2026-09-12",
        }
    ]
    assert "cyberpunk" in response.data["archetypes"]
    for gone in ("logical_rules", "cognitive_stats", "drift_history"):
        assert gone not in response.data
    drift_service.calculate_drift.assert_called_once_with(1, {"mode": "auto"})


def test_ai_debate_arena_view():
    factory = RequestFactory()
    request = factory.post(
        "/api/v1/cognition/debate-arena/",
        {"media_title": "Naruto", "topic": "Best Ninja"},
        content_type="application/json",
    )
    user = MagicMock()
    user.is_authenticated = True
    request.user = user

    debate_service = MagicMock()
    debate_service.run_debate.return_value = {
        "status": "success",
        "debate": "Naruto vs Sasuke",
    }

    with (
        _override(debate_service=debate_service),
        patch("animetix.api.cognition.deduct_berrix"),
        # `ensure_berrix` est le controle de solde ajoute le 2026-09-09 quand le
        # debit est passe APRES le debat : sans ce patch il interroge le Profile
        # d'un `MagicMock`, et le test echoue sur la plomberie au lieu de mesurer
        # la vue.
        patch("animetix.api.cognition.ensure_berrix"),
    ):
        with patch.object(AIDebateArenaView, "permission_classes", []):
            from rest_framework.test import force_authenticate  # noqa: E402

            view = AIDebateArenaView.as_view()
            force_authenticate(request, user=user)
            response = view(request)

            assert response.status_code == 200
            assert response.data["status"] == "success"
            assert response.data["debate"] == "Naruto vs Sasuke"


def test_neuro_memory_management_view_get():
    factory = RequestFactory()
    request = factory.get("/api/v1/cognition/neuro-memory/")
    user = MagicMock()
    user.id = 1
    user.is_authenticated = True
    request.user = user

    profiler = MagicMock()
    profiler.deduce_preference_rules.return_value = ["Rule 1", "Rule 2"]
    feedback_port = MagicMock()
    feedback_port.get_user_feedback.return_value = [{}, {}]

    with _override(profiler=profiler, feedback_port=feedback_port):
        with patch.object(NeuroMemoryManagementView, "permission_classes", []):
            from rest_framework.test import force_authenticate  # noqa: E402

            view = NeuroMemoryManagementView.as_view()
            force_authenticate(request, user=user)
            response = view(request)

            assert response.status_code == 200
            assert response.data["status"] == "success"
            assert len(response.data["deduced_rules"]) == 2
            assert response.data["total_signals"] == 2


def test_neuro_memory_management_view_post():
    factory = RequestFactory()
    request = factory.post(
        "/api/v1/cognition/neuro-memory/",
        {"action": "reset"},
        content_type="application/json",
    )
    user = MagicMock()
    user.is_authenticated = True
    request.user = user

    with (
        _override(profiler=MagicMock(), feedback_port=MagicMock()),
        patch.object(NeuroMemoryManagementView, "permission_classes", []),
        patch("animetix.api.cognition.AIFeedback"),
    ):
        from rest_framework.test import force_authenticate  # noqa: E402

        view = NeuroMemoryManagementView.as_view()
        force_authenticate(request, user=user)
        response = view(request)

        assert response.status_code == 200
        assert response.data["status"] == "success"
        assert response.data["message"] == "Neuro-Symbolic profile reset."
