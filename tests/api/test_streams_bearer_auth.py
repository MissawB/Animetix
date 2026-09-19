"""Les flux SSE doivent reconnaître un visiteur par son jeton Firebase.

Mesuré en prod le 2026-09-19 avec le compte de test (jeton valide, 409 Bx) :
`GET /api/v1/stream/agentic-rag/?q=…` → 402 « Vous devez être connecté », alors
que `POST /api/v1/companion/interact/` avec le même jeton → 200. Les vues de
`streams.py` sont des vues Django async qui lisaient `request.auser()`, donc la
session Django — qui n'existe jamais (auth Firebase seule, la route de login
Django n'a aucun appelant front). Même famille que les WebSockets du 12-09.

`astream_user` résout l'utilisateur comme DRF le ferait : session si elle est
authentifiée, sinon l'en-tête `Authorization: Bearer` via
`GoogleIdentityAuthentication`, sinon anonyme.
"""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from animetix.api import sse, streams as streams_mod
from django.contrib.auth.models import AnonymousUser
from django.test import RequestFactory


def _user(name="alice"):
    u = MagicMock()
    u.is_authenticated = True
    u.username = name
    return u


def _request(bearer=None, session_user=None):
    headers = {"HTTP_AUTHORIZATION": f"Bearer {bearer}"} if bearer else {}
    request = RequestFactory().get("/x", {"q": "why?"}, **headers)
    request.auser = AsyncMock(return_value=session_user or AnonymousUser())
    return request


@pytest.mark.asyncio
async def test_a_session_user_wins_and_the_token_is_never_verified():
    request = _request(bearer="tok", session_user=_user("session"))
    with patch.object(sse, "authenticate_firebase_token") as verify:
        user = await sse.astream_user(request)
    assert user.username == "session"
    verify.assert_not_called()


@pytest.mark.asyncio
async def test_a_bearer_token_authenticates_when_the_session_is_anonymous():
    request = _request(bearer="tok")
    with patch.object(
        sse, "authenticate_firebase_token", return_value=_user("firebase")
    ) as verify:
        user = await sse.astream_user(request)
    assert user.username == "firebase"
    verify.assert_called_once_with("tok")


@pytest.mark.asyncio
async def test_no_header_means_anonymous_without_touching_the_verifier():
    request = _request()
    with patch.object(sse, "authenticate_firebase_token") as verify:
        user = await sse.astream_user(request)
    assert isinstance(user, AnonymousUser)
    verify.assert_not_called()


@pytest.mark.asyncio
async def test_a_rejected_token_stays_anonymous():
    """`authenticate_firebase_token` rend None sur un jeton invalide/expiré :
    le visiteur reste anonyme et la garde de facturation rend 402 — pas 500."""
    request = _request(bearer="expired")
    with patch.object(sse, "authenticate_firebase_token", return_value=None):
        user = await sse.astream_user(request)
    assert isinstance(user, AnonymousUser)


@pytest.mark.asyncio
async def test_a_malformed_header_is_ignored():
    request = RequestFactory().get("/x", HTTP_AUTHORIZATION="Basic abc")
    request.auser = AsyncMock(return_value=AnonymousUser())
    with patch.object(sse, "authenticate_firebase_token") as verify:
        user = await sse.astream_user(request)
    assert isinstance(user, AnonymousUser)
    verify.assert_not_called()


@pytest.mark.asyncio
async def test_the_billing_guard_charges_the_bearer_user():
    """Le point qui était cassé en prod : la garde débite l'utilisateur du
    jeton, pas l'anonyme de la session."""
    request = _request(bearer="tok")
    firebase_user = _user("firebase")
    seen = {}

    def _deduct(user, cost, label):
        seen["user"] = user

    with (
        patch.object(sse, "authenticate_firebase_token", return_value=firebase_user),
        patch("animetix.api.billing.deduct_berrix", side_effect=_deduct),
    ):
        refusal = await streams_mod._charge_bx_or_402(request, "paradox", "x")
    assert refusal is None
    assert seen["user"] is firebase_user


@pytest.mark.asyncio
async def test_the_balance_check_uses_the_bearer_user_too():
    request = _request(bearer="tok")
    firebase_user = _user("firebase")
    seen = {}

    def _ensure(user, cost):
        seen["user"] = user

    with (
        patch.object(sse, "authenticate_firebase_token", return_value=firebase_user),
        patch("animetix.api.billing.ensure_berrix", side_effect=_ensure),
    ):
        refusal = await streams_mod._ensure_bx_or_402(request, "tree_of_thoughts")
    assert refusal is None
    assert seen["user"] is firebase_user


def test_no_stream_view_reads_the_session_directly():
    """Garde textuelle : tout `request.auser()` de streams.py doit passer par
    `astream_user`, sinon un flux repart en 402 pour tout visiteur."""
    import inspect

    src = inspect.getsource(streams_mod)
    assert "request.auser()" not in src
