from django.conf import settings


def test_gcp_workflows_settings():
    assert hasattr(settings, "GCP_WORKFLOW_ID")
    assert settings.GCP_WORKFLOW_ID == "manga-voice-pipeline"
    assert hasattr(settings, "GCP_LOCATION")
    assert settings.GCP_LOCATION == "europe-west1"


def test_the_eventarc_receiver_is_gone():
    """Retiré le 2026-09-25 : l'API Eventarc est désactivée sur le projet,
    aucun événement n'est jamais arrivé sur `api/events/gcs-upload/`."""
    import pytest
    from django.urls import NoReverseMatch, reverse

    assert not hasattr(settings, "EVENTARC_RECEIVER_URL")
    with pytest.raises(NoReverseMatch):
        reverse("eventarc-gcs-upload")
