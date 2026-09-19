"""L'appel long en flux (`animetix.api.long_call`), sur une vraie vue de lab.

Mesuré en prod le 2026-09-18 : le domaine coupe à 125 s, Cloud Run à 300 s,
un chargement de modèle prend des minutes. Ici : sans `Accept:
text/event-stream` rien ne change ; avec, la vue tourne dans un fil et le flux
porte `: open`, des battements, puis UN événement `result` avec le statut et le
corps de la vue — 200, 503 typé, 402 du solde, ou 500 si la vue lève.
"""

import json
from unittest.mock import MagicMock

import pytest
from animetix.api import long_call as lc
from animetix.containers import get_container
from animetix.models import Profile
from core.domain.entities.exceptions import EngineWarmingUpError
from core.utils.request_budget import remaining_seconds, request_budget
from django.urls import reverse
from rest_framework.test import APIClient

SOLDE = 500
# Le client annonce aussi JSON : DRF n'a pas de renderer `text/event-stream`
# et rendrait 406 ; la négociation retombe sur JSON, l'enveloppeur voit le flux.
STREAM = {"HTTP_ACCEPT": "text/event-stream, application/json;q=0.9"}


@pytest.fixture
def client(django_user_model):
    user = django_user_model.objects.create_user("fluxeur", password="x")
    Profile.objects.update_or_create(user=user, defaults={"wallet_balance": SOLDE})
    c = APIClient()
    c.force_authenticate(user=user)
    return c, user


@pytest.fixture
def clean_service():
    service = MagicMock()
    provider = get_container().core.manga_flow_service
    provider.override(service)
    yield service
    provider.reset_last_overriding()


@pytest.fixture(autouse=True)
def fast_stream(monkeypatch):
    # Pas dix secondes entre deux battements dans une suite de tests.
    monkeypatch.setattr(lc, "KEEPALIVE_EVERY_S", 0.0)
    monkeypatch.setattr(lc, "POLL_EVERY_S", 0.01)


def _png():
    from django.core.files.uploadedfile import SimpleUploadedFile

    return SimpleUploadedFile("p.png", b"file_content", content_type="image/png")


def _post(c, **extra):
    return c.post(
        reverse("api_manga_clean_lab"), {"image": _png()}, format="multipart", **extra
    )


def _events(response):
    raw = b"".join(response).decode("utf-8")  # Django rabat le générateur async
    events, comments = [], []
    for block in raw.split("\n\n"):
        if not block.strip():
            continue
        if block.startswith(":"):
            comments.append(block)
            continue
        fields = dict(line.split(": ", 1) for line in block.splitlines())
        events.append(fields)
    return comments, events


# --- sans l'en-tête : rien ne change -----------------------------------------


@pytest.mark.django_db(transaction=True)  # le fil du flux a sa propre connexion
def test_without_accept_the_view_answers_plain_json(client, clean_service):
    c, user = client
    clean_service.clean_manga_page.return_value = b"cleaned"
    r = _post(c)
    assert r.status_code == 200
    assert r["Content-Type"].startswith("application/json")
    assert "image" in r.data
    assert Profile.objects.get(user=user).wallet_balance < SOLDE


# --- avec l'en-tête : un flux --------------------------------------------------


@pytest.mark.django_db(transaction=True)  # le fil du flux a sa propre connexion
def test_a_success_streams_open_then_the_result(client, clean_service):
    c, user = client
    clean_service.clean_manga_page.return_value = b"cleaned"
    r = _post(c, **STREAM)

    assert r.status_code == 200
    assert r["Content-Type"].startswith("text/event-stream")
    assert r["Cache-Control"] == "no-cache"
    assert r["X-Accel-Buffering"] == "no"
    comments, events = _events(r)
    assert comments[0] == ": open"
    assert len(events) == 1 and events[0]["event"] == "result"
    result = json.loads(events[0]["data"])
    assert result["status"] == 200
    assert "image" in result["body"]
    assert Profile.objects.get(user=user).wallet_balance < SOLDE  # débité, une fois


@pytest.mark.django_db(transaction=True)  # le fil du flux a sa propre connexion
def test_a_typed_503_travels_inside_the_stream(client, clean_service):
    c, user = client
    clean_service.clean_manga_page.side_effect = EngineWarmingUpError("flux charge")
    r = _post(c, **STREAM)

    assert r.status_code == 200  # le transport ; le verdict est dans l'événement
    _, events = _events(r)
    result = json.loads(events[0]["data"])
    assert result["status"] == 503
    assert result["body"]["error"] == "warming_up"
    assert Profile.objects.get(user=user).wallet_balance == SOLDE


@pytest.mark.django_db(transaction=True)  # le fil du flux a sa propre connexion
def test_an_insufficient_balance_is_a_402_inside_the_stream(client, clean_service):
    c, user = client
    Profile.objects.filter(user=user).update(wallet_balance=0)
    r = _post(c, **STREAM)

    _, events = _events(r)
    result = json.loads(events[0]["data"])
    assert result["status"] == 402
    clean_service.clean_manga_page.assert_not_called()


@pytest.mark.django_db(transaction=True)  # le fil du flux a sa propre connexion
def test_a_bare_exception_becomes_a_500_inside_the_stream(client, clean_service):
    c, user = client
    clean_service.clean_manga_page.side_effect = KeyError("boom")
    r = _post(c, **STREAM)

    _, events = _events(r)
    result = json.loads(events[0]["data"])
    # La vue manga a son propre filet (`except Exception` → 500) ; l'enveloppeur
    # n'ajoute rien, il transporte.
    assert result["status"] == 500
    assert Profile.objects.get(user=user).wallet_balance == SOLDE


@pytest.mark.django_db(transaction=True)  # le fil du flux a sa propre connexion
def test_the_view_runs_under_the_long_budget(client, clean_service, monkeypatch):
    c, _ = client
    monkeypatch.setenv("LONG_CALL_BUDGET_S", "600")
    seen = {}

    def work(_image):
        seen["remaining"] = remaining_seconds()
        return b"cleaned"

    clean_service.clean_manga_page.side_effect = work
    _events(_post(c, **STREAM))
    assert 590 < seen["remaining"] <= 600


@pytest.mark.django_db(transaction=True)  # le fil du flux a sa propre connexion
def test_the_plain_json_path_runs_under_the_short_budget(
    client, clean_service, monkeypatch
):
    c, _ = client
    monkeypatch.setenv("LAB_REQUEST_BUDGET_S", "77")
    seen = {}

    def work(_image):
        seen["remaining"] = remaining_seconds()
        return b"cleaned"

    clean_service.clean_manga_page.side_effect = work
    _post(c)
    assert 70 < seen["remaining"] <= 77


# --- budget imbriqué -------------------------------------------------------------


def test_a_nested_default_budget_inherits_the_outer_deadline():
    with request_budget(600):
        with request_budget() as inner:  # ToT, débat, contrefactuel
            assert inner > 500  # et non les 110 s par défaut


def test_a_nested_explicit_budget_can_only_shorten():
    with request_budget(30):
        with request_budget(600) as inner:
            assert inner <= 30
