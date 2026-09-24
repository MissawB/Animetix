from unittest.mock import patch

import pytest
from animetix.bigquery_service import BigQueryTelemetryService


def test_telemetry_service_local_mode_logs():
    # Enforce non-production
    service = BigQueryTelemetryService()
    service.is_prod = False
    service.client = None

    with patch("animetix.bigquery_service.logger.info") as mock_log_info:
        res = service.stream_interaction(
            user_id=42, media_item_id=101, interaction_type="duel_win", weight=2.0
        )

    assert res is True
    mock_log_info.assert_called_once()
    log_msg = mock_log_info.call_args[0][0]
    assert "Simulating BigQuery Stream [user_interactions]" in log_msg
    assert "media_item_id': 101" in log_msg


@pytest.mark.django_db
def test_signals_trigger_tasks():
    from animetix.models import ArchetypeDriftSnapshot, DuelRoom  # noqa: E402
    from django.contrib.auth.models import User  # noqa: E402

    user = User.objects.create_user(username="sig_tester", password="pwd")

    with patch("animetix.tasks_client.enqueue_task") as mock_enqueue:
        # Create drift snapshot
        ArchetypeDriftSnapshot.objects.create(
            user=user,
            archetype_id="Shonen",
            intensity=0.8,
            shonen_affinity=0.9,
            seinen_affinity=0.2,
            logic_consistency=0.75,
        )

        # BigQuery n'a aucun dataset dans le projet et Cloud Tasks n'a jamais
        # tourné : plus de mise en file vers nulle part (2026-09-24).
        mock_enqueue.assert_not_called()

    with patch("animetix.tasks_client.enqueue_task") as mock_enqueue:
        # Create unfinished DuelRoom (should not trigger telemetry task)
        room = DuelRoom.objects.create(
            room_code="ABCD", player1=user, media_type="Anime", secret_title="Naruto"
        )
        assert mock_enqueue.call_count == 0

        # Mark finished
        room.is_finished = True
        room.save()
        mock_enqueue.assert_not_called()


@pytest.mark.django_db
def test_sync_recommendations_command():
    from animetix.models import MediaItem, UserRecommendation  # noqa: E402
    from django.contrib.auth.models import User  # noqa: E402
    from django.core.management import call_command  # noqa: E402

    user = User.objects.create_user(username="command_tester", password="pwd")
    media = MediaItem.objects.create(
        external_id="456", media_type="Anime", title="Naruto"
    )

    # Assert table starts empty
    assert UserRecommendation.objects.count() == 0

    # Call the Django management command
    call_command("sync_bigquery_recommendations")

    # Assert recommendations are generated and synced (fallback mock recommendations)
    assert UserRecommendation.objects.filter(user=user).exists()
    rec = UserRecommendation.objects.get(user=user, media_item=media)
    assert rec.rank == 1
    assert rec.score == 4.5


@pytest.mark.django_db
def test_saving_a_media_item_queues_no_per_item_sync():
    """~45 000 fiches par passage du catalogue : la synchro graphe/vecteurs se
    fait en lot par les jobs, plus par une tâche par fiche (2026-09-24)."""
    from animetix.models import MediaItem  # noqa: E402

    with patch("animetix.tasks_client.enqueue_task") as mock_enqueue:
        MediaItem.objects.create(
            media_type="Anime", external_id="sig-1", title="Sig", metadata={}
        )
    mock_enqueue.assert_not_called()
