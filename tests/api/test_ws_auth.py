"""Authentification WebSocket par jeton Firebase.

L'app s'authentifie par jeton Bearer sur chaque requête HTTP et n'ouvre
jamais de session Django : `AuthMiddlewareStack` rend donc `scope["user"]`
anonyme pour tout le monde, et les consumers qui en dépendent (Duel,
Notifications, Club, Sketchix) tournent à vide en production. Le middleware
lit le jeton dans le sous-protocole `["bearer", <token>]` — jamais dans
l'URL, qui finit dans les journaux d'accès — et pose l'utilisateur.
"""

from unittest.mock import AsyncMock, MagicMock

import pytest
from animetix import ws_auth
from animetix.consumers.base import BaseConsumer
from django.contrib.auth.models import AnonymousUser


def _scope(subprotocols=None, user=None):
    scope = {"type": "websocket", "subprotocols": subprotocols or []}
    if user is not None:
        scope["user"] = user
    return scope


def test_bearer_subprotocol_token_reads_the_second_entry():
    assert ws_auth.bearer_subprotocol_token(_scope(["bearer", "tok"])) == "tok"
    assert ws_auth.bearer_subprotocol_token(_scope(["other", "tok"])) is None
    assert ws_auth.bearer_subprotocol_token(_scope(["bearer"])) is None
    assert ws_auth.bearer_subprotocol_token(_scope()) is None


def test_authenticate_firebase_token_uses_the_drf_authenticator(mocker):
    user = MagicMock(id=7)
    auth = mocker.patch.object(ws_auth, "GoogleIdentityAuthentication")
    auth.return_value.authenticate.return_value = (user, {"sub": "x"})
    assert ws_auth.authenticate_firebase_token("tok") is user
    req = auth.return_value.authenticate.call_args.args[0]
    assert req.META == {"HTTP_AUTHORIZATION": "Bearer tok"}


def test_authenticate_firebase_token_swallows_authentication_failed(mocker):
    from rest_framework.exceptions import AuthenticationFailed

    auth = mocker.patch.object(ws_auth, "GoogleIdentityAuthentication")
    auth.return_value.authenticate.side_effect = AuthenticationFailed("nope")
    assert ws_auth.authenticate_firebase_token("tok") is None


# Le jeton résolu passe par `database_sync_to_async`, qui appelle
# `close_old_connections()` : si un test antérieur a laissé une connexion dans
# ce fil, la toucher sans marque `django_db` lève « Database access not
# allowed » (CI 2026-10-01, vert seul ou sous Windows).
@pytest.mark.django_db
@pytest.mark.asyncio
async def test_middleware_sets_user_from_a_valid_token(mocker):
    user = MagicMock(id=7, is_anonymous=False)
    mocker.patch.object(ws_auth, "authenticate_firebase_token", return_value=user)
    inner = AsyncMock()
    mw = ws_auth.FirebaseTokenAuthMiddleware(inner)
    await mw(_scope(["bearer", "tok"], user=AnonymousUser()), "recv", "send")
    scope = inner.await_args.args[0]
    assert scope["user"] is user


@pytest.mark.django_db
@pytest.mark.asyncio
async def test_middleware_keeps_anonymous_on_invalid_token(mocker):
    mocker.patch.object(ws_auth, "authenticate_firebase_token", return_value=None)
    inner = AsyncMock()
    anon = AnonymousUser()
    await ws_auth.FirebaseTokenAuthMiddleware(inner)(
        _scope(["bearer", "bad"], user=anon), "recv", "send"
    )
    assert inner.await_args.args[0]["user"] is anon


@pytest.mark.asyncio
async def test_middleware_never_overrides_a_session_user(mocker):
    verify = mocker.patch.object(ws_auth, "authenticate_firebase_token")
    session_user = MagicMock(id=3, is_anonymous=False)
    inner = AsyncMock()
    await ws_auth.FirebaseTokenAuthMiddleware(inner)(
        _scope(["bearer", "tok"], user=session_user), "recv", "send"
    )
    verify.assert_not_called()
    assert inner.await_args.args[0]["user"] is session_user


@pytest.mark.asyncio
async def test_middleware_without_subprotocol_does_nothing(mocker):
    verify = mocker.patch.object(ws_auth, "authenticate_firebase_token")
    inner = AsyncMock()
    anon = AnonymousUser()
    await ws_auth.FirebaseTokenAuthMiddleware(inner)(_scope(user=anon), "recv", "send")
    verify.assert_not_called()
    assert inner.await_args.args[0]["user"] is anon


@pytest.mark.asyncio
async def test_middleware_ignores_non_websocket_scopes(mocker):
    verify = mocker.patch.object(ws_auth, "authenticate_firebase_token")
    inner = AsyncMock()
    scope = {"type": "http", "subprotocols": ["bearer", "tok"]}
    await ws_auth.FirebaseTokenAuthMiddleware(inner)(scope, "recv", "send")
    verify.assert_not_called()


# Un navigateur qui a proposé des sous-protocoles FERME la connexion si le
# serveur n'en confirme aucun : tout consumer doit répondre « bearer ».
@pytest.mark.asyncio
async def test_base_consumer_accept_echoes_the_bearer_subprotocol(mocker):
    c = BaseConsumer()
    c.scope = _scope(["bearer", "tok"])
    parent = mocker.patch(
        "channels.generic.websocket.AsyncWebsocketConsumer.accept", new=AsyncMock()
    )
    await c.accept()
    parent.assert_awaited_once_with(subprotocol="bearer")


@pytest.mark.asyncio
async def test_base_consumer_accept_without_subprotocol_is_unchanged(mocker):
    c = BaseConsumer()
    c.scope = _scope()
    parent = mocker.patch(
        "channels.generic.websocket.AsyncWebsocketConsumer.accept", new=AsyncMock()
    )
    await c.accept()
    parent.assert_awaited_once_with(subprotocol=None)


@pytest.mark.asyncio
async def test_base_consumer_accept_keeps_an_explicit_subprotocol(mocker):
    c = BaseConsumer()
    c.scope = _scope(["bearer", "tok"])
    parent = mocker.patch(
        "channels.generic.websocket.AsyncWebsocketConsumer.accept", new=AsyncMock()
    )
    await c.accept(subprotocol="custom")
    parent.assert_awaited_once_with(subprotocol="custom")
