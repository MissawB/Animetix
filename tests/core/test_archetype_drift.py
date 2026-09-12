from unittest.mock import MagicMock

from core.domain.services.archetype_drift_service import ArchetypeDriftService


def test_calculate_drift_no_user():
    service = ArchetypeDriftService(
        feedback_port=MagicMock(), memory_service=MagicMock(), repository=MagicMock()
    )
    config = service.calculate_drift(user_id=None)
    assert config.archetype_id == "default"
    assert config.primary_accent == "#FD7706"


def test_calculate_drift_with_user():
    feedback_mock = MagicMock()
    feedback_mock.get_user_feedback.return_value = [
        {"is_positive": True, "input_context": "I love shonen", "output_text": ""}
    ]

    repo_mock = MagicMock()
    repo_mock.get_user_gameplay_history.return_value = []
    repo_mock.get_user_creative_history.return_value = []

    service = ArchetypeDriftService(
        feedback_port=feedback_mock, memory_service=MagicMock(), repository=repo_mock
    )
    config = service.calculate_drift(user_id=1)

    assert config.archetype_id == "shonen"
    assert config.primary_accent == "#FFA500"  # From ARCHETYPE_VISUAL_MAP for "shonen"
    assert config.aura_type == "fire"
    assert config.aura_intensity == 1.0


def test_tally_compte_les_mentions_par_source_et_score_of_les_pondere():
    from core.domain.services.archetype_drift_service import score_of

    feedback = MagicMock()
    feedback.get_user_feedback.return_value = [
        {"input_context": "un shonen nerveux", "output_text": "", "is_positive": True},
        {"input_context": "shonen", "output_text": "", "is_positive": False},  # ignoré
    ]
    repo = MagicMock()
    repo.get_user_gameplay_history.return_value = [{"target": "Berserk"}]
    repo.get_user_creative_history.return_value = [
        {"art_style": "Cyberpunk"},
        {"art_style": "cyberpunk neon"},
    ]
    memory = MagicMock()
    memory.get_user_memories.return_value = ["aime le shonen et le mecha"]

    service = ArchetypeDriftService(
        feedback_port=feedback, memory_service=memory, repository=repo
    )
    counts = service.tally(user_id=1)

    assert counts["cyberpunk"] == {
        "feedback": 0,
        "games": 0,
        "fusions": 2,
        "memories": 0,
    }
    assert counts["shonen"] == {"feedback": 1, "games": 0, "fusions": 0, "memories": 1}
    assert counts["mecha"]["memories"] == 1
    # Un titre d'œuvre ne porte pas le nom d'un archétype : les parties ne comptent pas.
    assert all(c["games"] == 0 for c in counts.values())
    assert score_of(counts["shonen"]) == 2.5
    # Le choix de l'archétype lit le même comptage.
    assert service.calculate_drift(user_id=1).archetype_id in {"cyberpunk", "shonen"}
    assert service.tally(user_id=0) == {
        arch: {"feedback": 0, "games": 0, "fusions": 0, "memories": 0}
        for arch in service.tally(user_id=0)
    }
