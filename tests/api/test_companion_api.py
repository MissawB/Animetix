from unittest.mock import MagicMock

import pytest
from animetix.containers import container
from dependency_injector import providers
from django.urls import reverse
from rest_framework import status


@pytest.fixture(autouse=True)
def mock_guardrail_service():
    mock_guard = MagicMock()
    mock_guard.validate_input.return_value = {"is_safe": True}
    mock_guard.validate_output.return_value = {"is_safe": True}
    with container.core.guardrail_service.override(providers.Object(mock_guard)):
        yield mock_guard


@pytest.fixture
def mock_user(db):
    from django.contrib.auth.models import User  # noqa: E402

    user = User.objects.create_user(username="testuser", password="password")
    return user


@pytest.mark.django_db
class TestCompanionAPI:
    def test_companion_interact_authenticated_only(self, api_client):
        url = reverse("api_companion_interact")
        response = api_client.post(url, {})
        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_companion_interact_success(self, api_client, mock_user):
        api_client.force_authenticate(user=mock_user)
        url = reverse("api_companion_interact")

        data = {
            "mentor_id": "sensei",
            "user_message": "Hello Sensei!",
            "context_url": "http://example.com",
        }

        # We need to mock CompanionService and UsagePort
        mock_companion_service = MagicMock()
        mock_companion_service.generate_response.return_value = "Response from Sensei"

        mock_usage_port = MagicMock()
        mock_usage_port.check_quota.return_value = True

        with (
            container.core.companion_service.override(
                providers.Object(mock_companion_service)
            ),
            container.infrastructure.usage_port.override(
                providers.Object(mock_usage_port)
            ),
        ):
            response = api_client.post(url, data, format="json")

            assert response.status_code == status.HTTP_200_OK
            assert response.data["response"] == "Response from Sensei"
            assert "history" in response.data
            # Verify history was updated in session
            assert len(response.data["history"]) == 2  # user + assistant

    def test_companion_interact_quota_exceeded(self, api_client, mock_user):
        api_client.force_authenticate(user=mock_user)
        url = reverse("api_companion_interact")

        # The interaction costs Berrix; drain the wallet so the deduction is
        # refused (HTTP 402) before any LLM call happens.
        mock_user.profile.wallet_balance = 0
        mock_user.profile.save()

        response = api_client.post(
            url, {"mentor_id": "sensei", "user_message": "msg"}, format="json"
        )
        assert response.status_code == status.HTTP_402_PAYMENT_REQUIRED


# --- L'appel long en flux --------------------------------------------------
#
# Prod, 2026-10-01 : un tour de compagnon a pris 200 s (réveil du brain + 27B)
# et le Worker Cloudflare coupe à 125 s → « Erreur 524 » côté visiteur. La vue
# passe sous `@long_call` ; son historique vit dans la SESSION, que
# SessionMiddleware enregistre au renvoi de la réponse — donc AVANT que le fil
# du flux ait écrit le tour. Ces tests verrouillent les deux.

STREAM = {"HTTP_ACCEPT": "text/event-stream, application/json;q=0.9"}


def _result(response):
    import json  # noqa: E402

    raw = b"".join(response).decode("utf-8")
    for block in raw.split("\n\n"):
        if block.startswith("event: result"):
            fields = dict(line.split(": ", 1) for line in block.splitlines())
            return json.loads(fields["data"])
    raise AssertionError(f"aucun événement result dans le flux : {raw[:200]!r}")


@pytest.fixture
def fast_stream(monkeypatch):
    from animetix.api import long_call as lc  # noqa: E402

    monkeypatch.setattr(lc, "KEEPALIVE_EVERY_S", 0.0)
    monkeypatch.setattr(lc, "POLL_EVERY_S", 0.01)


@pytest.mark.django_db(transaction=True)  # le fil du flux a sa propre connexion
def test_a_streamed_turn_is_served_and_remembered_by_the_next_one(fast_stream):
    from animetix.models import Profile  # noqa: E402
    from django.contrib.auth.models import User  # noqa: E402
    from rest_framework.test import APIClient  # noqa: E402

    user = User.objects.create_user(username="flux-compagnon", password="x")
    Profile.objects.update_or_create(user=user, defaults={"wallet_balance": 500})
    client = APIClient()
    client.force_authenticate(user=user)

    # La vue complète la liste APRÈS l'appel : on photographie l'historique
    # tel que le moteur l'a reçu.
    seen, replies = [], iter(["Premier.", "Second."])

    def generate_response(**kwargs):
        seen.append([dict(turn) for turn in kwargs["history"]])
        return next(replies)

    companion = MagicMock()
    companion.generate_response.side_effect = generate_response
    with container.core.companion_service.override(providers.Object(companion)):
        url = reverse("api_companion_interact")
        first = client.post(
            url, {"mentor_id": "sensei", "user_message": "Un"}, format="json", **STREAM
        )
        assert first["Content-Type"].startswith("text/event-stream")
        r1 = _result(first)
        assert r1["status"] == 200 and r1["body"]["response"] == "Premier."

        second = client.post(
            url,
            {"mentor_id": "sensei", "user_message": "Deux"},
            format="json",
            **STREAM,
        )
        r2 = _result(second)

    assert r2["status"] == 200
    # Le second tour voit le premier : l'historique a survécu au fil.
    assert seen[0] == []
    assert seen[1] == [
        {"role": "user", "content": "Un"},
        {"role": "assistant", "content": "Premier."},
    ]
    assert len(r2["body"]["history"]) == 4
