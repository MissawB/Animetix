"""La note d'un dessin : contrôles avant, inférence, débit APRÈS (jamais sur
un échec), écriture dans la clé de statut du joueur, refresh du salon."""

import base64
import io
from unittest.mock import AsyncMock, MagicMock

import pytest
from animetix.containers import get_container
from animetix.models import GameplaySession, Profile, WalletTransaction
from core.domain.exceptions import InferenceError
from core.domain.services import sketchix_room as sr
from core.domain.services.sketchix_scoring import ScoreResult
from django.contrib.auth.models import User
from django.core.cache import cache
from django.urls import reverse
from PIL import Image
from rest_framework.test import APIClient


def _png(size=(64, 64)) -> str:
    buf = io.BytesIO()
    Image.new("RGB", size, "white").save(buf, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


@pytest.fixture(autouse=True)
def _character_calibrated_as_in_v1(monkeypatch):
    """Ces tests exercent la MÉCANIQUE de la note (coût, statuts, cache,
    routage) et ont été écrits quand `character` était calibré. Depuis la
    Mesure 3 (2026-09-18), aucun style ne l'est en prod ; on rend ici
    l'échelle photo v1 au style `character` pour que la mécanique reste
    couverte sans prétendre que la calibration est valide. Les tests de
    politique (config, consumer) posent leurs bornes eux-mêmes."""
    from core.domain.services import sketchix_scoring as sx

    monkeypatch.setitem(sx.BOUNDS, "character", sx._CHARACTER_BOUNDS)


@pytest.fixture
def player(db):
    client = APIClient()
    user = User.objects.create_user(username="drawer", password="pw")
    Profile.objects.filter(user=user).update(wallet_balance=100)
    client.force_authenticate(user=user)
    return client, user


@pytest.fixture
def scoring():
    mock = MagicMock()
    mock.reference_vector.return_value = [1.0, 0.0]
    mock.score_drawing.return_value = ScoreResult(score=73, raw=0.61, recognized_rank=2)
    c = get_container()
    c.core.sketchix_scoring_service.override(mock)
    yield mock
    c.core.sketchix_scoring_service.reset_last_overriding()


@pytest.fixture
def quota_ok():
    c = get_container()
    port = MagicMock()
    port.check_quota.return_value = True
    c.infrastructure.usage_port.override(port)
    yield port
    c.infrastructure.usage_port.reset_last_overriding()


@pytest.fixture
def room():
    cache.clear()
    r = sr.fresh_room()
    r["host"] = "cid-1"
    r["state"] = "scoring"
    r["round"] = sr.new_round(
        1,
        {"title": "Chara", "image": "https://img/x.png", "external_id": "42"},
        0.0,
        60,
    )
    r["round"]["scoring_since"] = 60.0
    r["players"] = {
        "cid-1": {"name": "D", "channel": "ch", "user_id": None, "total_score": 0}
    }
    cache.set(sr.room_key("ABC"), r, sr.ROOM_TTL)
    return r


def _bind(room, user):
    room["players"]["cid-1"]["user_id"] = user.id
    cache.set(sr.room_key("ABC"), room, sr.ROOM_TTL)


def _post(client, **over):
    body = {"room_code": "abc", "cid": "cid-1", "image": _png()}
    body.update(over)
    return client.post(reverse("api_sketchix_score"), body, format="json")


@pytest.fixture
def frozen_now(mocker):
    from animetix.api.games import sketchix as view

    mocker.patch.object(view, "now", return_value=70.0)
    layer = mocker.patch.object(view, "get_channel_layer")
    # `async_to_sync` exige une vraie coroutine : un MagicMock lèverait TypeError.
    layer.return_value.group_send = AsyncMock()
    return view


@pytest.mark.django_db
def test_anonymous_is_401(room):
    res = APIClient().post(reverse("api_sketchix_score"), {}, format="json")
    assert res.status_code in (401, 403)


@pytest.mark.django_db
def test_unknown_room_is_404(player, scoring, quota_ok, frozen_now):
    client, user = player
    assert _post(client, room_code="zzzzz").status_code == 404


@pytest.mark.django_db
def test_cid_of_another_user_is_403(player, scoring, quota_ok, room, frozen_now):
    client, user = player
    room["players"]["cid-1"]["user_id"] = user.id + 1
    cache.set(sr.room_key("ABC"), room, sr.ROOM_TTL)
    assert _post(client).status_code == 403


@pytest.mark.django_db
def test_outside_window_is_409(player, scoring, quota_ok, room, frozen_now):
    client, user = player
    room["state"] = "results"
    _bind(room, user)
    assert _post(client).status_code == 409


@pytest.mark.django_db
def test_already_scored_is_409(player, scoring, quota_ok, room, frozen_now):
    client, user = player
    _bind(room, user)
    cache.set(
        sr.status_key("ABC", 0, 1, "cid-1"),
        {"status": "scored", "score": 1},
        sr.ROOM_TTL,
    )
    assert _post(client).status_code == 409
    scoring.score_drawing.assert_not_called()


@pytest.mark.django_db
def test_invalid_image_is_400(player, scoring, quota_ok, room, frozen_now):
    client, user = player
    _bind(room, user)
    assert _post(client, image="data:image/png;base64,bm9wZQ==").status_code == 400
    assert _post(client, image=_png((600, 600))).status_code == 400
    # Data-URL sans virgule : `.split(",", 1)[1]` ne doit jamais lever
    # d'IndexError non rattrapée (500) — c'est une image invalide, pas un bug.
    assert _post(client, image="data:image/png;base64").status_code == 400


@pytest.mark.django_db
def test_quota_exceeded_is_403_before_inference(
    player, scoring, quota_ok, room, frozen_now
):
    client, user = player
    _bind(room, user)
    quota_ok.check_quota.return_value = False
    assert _post(client).status_code == 403
    scoring.score_drawing.assert_not_called()


@pytest.mark.django_db
def test_insufficient_balance_is_402_before_inference(
    player, scoring, quota_ok, room, frozen_now
):
    client, user = player
    _bind(room, user)
    Profile.objects.filter(user=user).update(wallet_balance=2)
    assert _post(client).status_code == 402
    scoring.score_drawing.assert_not_called()


@pytest.mark.django_db
def test_success_scores_charges_once_and_writes_status(
    player, scoring, quota_ok, room, frozen_now
):
    client, user = player
    _bind(room, user)
    res = _post(client)
    assert res.status_code == 200
    # `PersonalizationMiddleware` (globale, hors périmètre de cette tâche) ajoute
    # `meta.visual_config` à TOUTE réponse JSON d'un utilisateur authentifié
    # (cf. tests/contracts/games/vision_guess_scored.json) : on isole les clés
    # que la vue elle-même produit plutôt que de coupler ce test à cette valeur.
    body = res.json()
    assert {k: body[k] for k in ("score", "raw", "recognized_rank")} == {
        "score": 73,
        "raw": 0.61,
        "recognized_rank": 2,
    }
    assert Profile.objects.get(user=user).wallet_balance == 94
    assert WalletTransaction.objects.filter(user=user).count() == 1
    assert cache.get(sr.status_key("ABC", 0, 1, "cid-1")) == {
        "status": "scored",
        "score": 73,
        "raw": 0.61,
        "recognized_rank": 2,
    }
    s = GameplaySession.objects.get(user=user, game_mode="sketchix")
    assert (
        s.target_item == "Chara"
        and s.was_won is True
        and s.history == [{"score": 73, "raw": 0.61, "recognized_rank": 2}]
    )
    scoring.reference_vector.assert_called_once_with(
        "character", "42", image_url="https://img/x.png"
    )
    scoring.score_drawing.assert_called_once()
    assert scoring.score_drawing.call_args.args[0] == "character"
    quota_ok.log_usage.assert_called_once_with(
        engine="ccip:sketchix", units=1, user_id=user.id
    )
    assert s.media_type == "Character"
    frozen_now.get_channel_layer.return_value.group_send.assert_awaited_once_with(
        sr.group_name("ABC"), {"type": "refresh_state"}
    )


@pytest.mark.django_db
def test_inference_failure_is_503_marks_failed_and_costs_nothing(
    player, scoring, quota_ok, room, frozen_now
):
    client, user = player
    _bind(room, user)
    scoring.score_drawing.side_effect = InferenceError("brain down")
    assert _post(client).status_code == 503
    assert Profile.objects.get(user=user).wallet_balance == 100
    assert cache.get(sr.status_key("ABC", 0, 1, "cid-1"))["status"] == "failed"


@pytest.mark.django_db
def test_slot_is_marked_in_flight_before_inference(
    player, scoring, quota_ok, room, frozen_now
):
    """Avant l'appel GPU, la clé de statut porte `pending` + `inflight_since` :
    c'est ce marqueur qui retient la manche pendant un brain froid."""
    client, user = player
    _bind(room, user)
    seen = {}

    def _capture(*_a, **_k):
        seen["status"] = cache.get(sr.status_key("ABC", 0, 1, "cid-1"))
        return ScoreResult(score=73, raw=0.61, recognized_rank=2)

    scoring.score_drawing.side_effect = _capture
    assert _post(client).status_code == 200
    assert seen["status"]["status"] == "pending"
    assert seen["status"]["inflight_since"] == 70.0
    assert sr.is_in_flight(seen["status"])
    assert cache.get(sr.status_key("ABC", 0, 1, "cid-1"))["status"] == "scored"


@pytest.mark.django_db
def test_round_closed_during_inference_is_409_and_costs_nothing(
    player, scoring, quota_ok, room, frozen_now
):
    """Plafond dur atteint pendant l'inférence : la manche est déjà dans
    l'historique, la note n'a nulle part où compter — aucun Bx prélevé."""
    client, user = player
    _bind(room, user)

    def _close_room(*_a, **_k):
        closed = cache.get(sr.room_key("ABC"))
        closed["state"] = "results"
        cache.set(sr.room_key("ABC"), closed, sr.ROOM_TTL)
        return ScoreResult(score=73, raw=0.61, recognized_rank=2)

    scoring.score_drawing.side_effect = _close_room
    res = _post(client)
    assert res.status_code == 409
    assert res.json()["error"] == "Manche terminée, aucun Bx prélevé."
    assert Profile.objects.get(user=user).wallet_balance == 100
    assert WalletTransaction.objects.filter(user=user).count() == 0
    assert cache.get(sr.status_key("ABC", 0, 1, "cid-1"))["status"] == "failed"
    assert not GameplaySession.objects.filter(user=user).exists()
    frozen_now.get_channel_layer.return_value.group_send.assert_awaited_once_with(
        sr.group_name("ABC"), {"type": "refresh_state"}
    )


@pytest.mark.django_db
def test_next_round_started_during_inference_is_409_and_costs_nothing(
    player, scoring, quota_ok, room, frozen_now
):
    """Même garde sur l'index : l'hôte a relancé (manche 2 en `drawing`)."""
    client, user = player
    _bind(room, user)

    def _next_round(*_a, **_k):
        r = cache.get(sr.room_key("ABC"))
        r["state"] = "drawing"
        r["round"]["index"] = 2
        cache.set(sr.room_key("ABC"), r, sr.ROOM_TTL)
        return ScoreResult(score=73, raw=0.61, recognized_rank=2)

    scoring.score_drawing.side_effect = _next_round
    assert _post(client).status_code == 409
    assert Profile.objects.get(user=user).wallet_balance == 100
    assert cache.get(sr.status_key("ABC", 0, 1, "cid-1"))["status"] == "failed"


@pytest.mark.django_db
def test_gameplay_session_failure_still_returns_200_and_charges_once(
    player, scoring, quota_ok, room, frozen_now, mocker
):
    """Le débit et la note sont acquis dès que le Bx est prélevé : la
    journalisation (historique de partie) est du best-effort — sa panne ne
    doit jamais retransformer une note gagnée et payée en 500."""
    client, user = player
    _bind(room, user)
    mocker.patch.object(
        GameplaySession.objects, "create", side_effect=RuntimeError("db down")
    )
    res = _post(client)
    assert res.status_code == 200
    body = res.json()
    assert {k: body[k] for k in ("score", "raw", "recognized_rank")} == {
        "score": 73,
        "raw": 0.61,
        "recognized_rank": 2,
    }
    assert Profile.objects.get(user=user).wallet_balance == 94
    assert WalletTransaction.objects.filter(user=user).count() == 1
    assert cache.get(sr.status_key("ABC", 0, 1, "cid-1"))["status"] == "scored"


@pytest.mark.django_db
def test_payment_required_mid_request_is_402_marks_failed_and_costs_nothing(
    player, scoring, quota_ok, room, frozen_now, mocker
):
    """Course rare : le solde se vide entre le contrôle et le débit (une
    autre requête concurrente l'a consommé). Le brain a déjà tourné, mais
    aucun Bx n'est prélevé — la manche ne doit pas rester bloquée."""
    from animetix.api.billing import PaymentRequired
    from animetix.api.games import sketchix as view_module

    client, user = player
    _bind(room, user)
    mocker.patch.object(view_module, "deduct_berrix", side_effect=PaymentRequired())
    res = _post(client)
    assert res.status_code == 402
    assert cache.get(sr.status_key("ABC", 0, 1, "cid-1")) == {
        "status": "failed",
        "score": None,
        "raw": None,
        "recognized_rank": None,
    }
    assert WalletTransaction.objects.filter(user=user).count() == 0


@pytest.mark.django_db
def test_reference_vector_is_cached_in_round(
    player, scoring, quota_ok, room, frozen_now
):
    client, user = player
    _bind(room, user)
    _post(client)
    assert (
        cache.get(sr.room_key("ABC"))["round"].get("reference_vec") is None
    )  # jamais dans le salon
    assert cache.get("sketchix_ref_character_42") == [1.0, 0.0]
    cache.set(sr.status_key("ABC", 0, 1, "cid-1"), None)
    _post(client)
    scoring.reference_vector.assert_called_once()


# --- v2 : mode et style sont contrôlés AVANT tout coût


def _set_settings(room, **over):
    room["settings"] = {**room["settings"], **over}


@pytest.mark.django_db
def test_uncalibrated_style_is_409_before_inference_and_costs_nothing(
    player, scoring, quota_ok, room, frozen_now
):
    client, user = player
    _set_settings(room, style="poster")
    _bind(room, user)
    res = _post(client)
    assert res.status_code == 409
    assert res.json()["error"] == "Style non calibré pour la note IA."
    scoring.reference_vector.assert_not_called()
    scoring.score_drawing.assert_not_called()
    quota_ok.check_quota.assert_not_called()
    assert Profile.objects.get(user=user).wallet_balance == 100
    assert WalletTransaction.objects.filter(user=user).count() == 0
    assert cache.get(sr.status_key("ABC", 0, 1, "cid-1")) is None


@pytest.mark.django_db
def test_manga_style_is_409_while_uncalibrated(
    player, scoring, quota_ok, room, frozen_now
):
    client, user = player
    _set_settings(room, style="manga")
    _bind(room, user)
    assert _post(client).status_code == 409
    scoring.score_drawing.assert_not_called()


@pytest.mark.django_db
def test_free_mode_is_409_before_inference_and_costs_nothing(
    player, scoring, quota_ok, room, frozen_now
):
    client, user = player
    _set_settings(room, mode="free")
    _bind(room, user)
    res = _post(client)
    assert res.status_code == 409
    assert res.json()["error"] == "Mode gratuit : pas de note IA."
    scoring.score_drawing.assert_not_called()
    quota_ok.check_quota.assert_not_called()
    assert Profile.objects.get(user=user).wallet_balance == 100


@pytest.mark.django_db
def test_mode_and_style_are_checked_after_the_cid_and_before_the_window(
    player, scoring, quota_ok, room, frozen_now
):
    """Le 403 `cid` garde la priorité ; le 409 de style vient AVANT la
    fenêtre de soumission (un salon en `results` avec un style non calibré
    répond d'abord sur le style)."""
    client, user = player
    _set_settings(room, style="poster")
    room["players"]["cid-1"]["user_id"] = user.id + 1
    cache.set(sr.room_key("ABC"), room, sr.ROOM_TTL)
    assert _post(client).status_code == 403
    room["state"] = "results"
    _bind(room, user)
    res = _post(client)
    assert res.status_code == 409
    assert res.json()["error"] == "Style non calibré pour la note IA."


@pytest.mark.django_db
def test_room_without_settings_scores_as_character_in_ai_mode(
    player, scoring, quota_ok, room, frozen_now
):
    """Un salon v1 encore en cache (sans `settings`) reste notable."""
    client, user = player
    room.pop("settings", None)
    _bind(room, user)
    assert _post(client).status_code == 200
    scoring.reference_vector.assert_called_once_with(
        "character", "42", image_url="https://img/x.png"
    )


@pytest.mark.django_db
def test_hardcore_reference_is_the_original_never_the_data_url(
    player, scoring, quota_ok, room, frozen_now
):
    _set_settings(room, hardcore=True)
    room["round"]["subject"] = {
        "title": "Chara",
        "image": "data:image/png;base64,AAAA",
        "original_image": "https://orig",
        "external_id": "42",
    }
    client, user = player
    _bind(room, user)
    assert _post(client).status_code == 200
    scoring.reference_vector.assert_called_once_with(
        "character", "42", image_url="https://orig"
    )


@pytest.mark.django_db
def test_manga_subject_with_image_ref_reads_the_storage_bytes(
    player, scoring, quota_ok, room, frozen_now, mocker, monkeypatch
):
    """La planche manga n'a pas d'URL publique : le sujet porte `image_ref`
    (nom du fichier storage) et la référence est encodée depuis les octets."""
    from core.domain.services import sketchix_scoring

    monkeypatch.setitem(sketchix_scoring.BOUNDS, "manga", (0.1, 0.9))
    _set_settings(room, style="manga")
    room["round"]["subject"] = {
        "title": "Planche",
        "image": "/media/sketchix/p.jpg",
        "image_ref": "sketchix/p.jpg",
        "external_id": "7",
    }
    client, user = player
    _bind(room, user)
    read = mocker.patch.object(frozen_now, "read_storage", return_value=b"panel")
    res = _post(client)
    assert res.status_code == 200
    read.assert_called_once_with("sketchix/p.jpg")
    scoring.reference_vector.assert_called_once_with("manga", "7", image_bytes=b"panel")
    assert scoring.score_drawing.call_args.args[0] == "manga"
    assert cache.get("sketchix_ref_manga_7") == [1.0, 0.0]
    quota_ok.log_usage.assert_called_once_with(
        engine="clip:sketchix", units=1, user_id=user.id
    )
    s = GameplaySession.objects.get(user=user, game_mode="sketchix")
    assert s.media_type == "MangaPanel"


@pytest.mark.django_db
def test_poster_subject_once_calibrated_scores_with_anime_media_type(
    player, scoring, quota_ok, room, frozen_now, monkeypatch
):
    from core.domain.services import sketchix_scoring

    monkeypatch.setitem(sketchix_scoring.BOUNDS, "poster", (0.1, 0.9))
    _set_settings(room, style="poster")
    room["round"]["subject"] = {
        "title": "Anime X",
        "image": "https://img/poster.jpg",
        "external_id": "42",
    }
    client, user = player
    _bind(room, user)
    assert _post(client).status_code == 200
    scoring.reference_vector.assert_called_once_with(
        "poster", "42", image_url="https://img/poster.jpg"
    )
    assert cache.get("sketchix_ref_poster_42") == [1.0, 0.0]
    assert (
        GameplaySession.objects.get(user=user, game_mode="sketchix").media_type
        == "Anime"
    )


@pytest.mark.django_db
def test_reference_cache_is_keyed_by_style(
    player, scoring, quota_ok, room, frozen_now, monkeypatch
):
    """Un vecteur CCIP mis en cache pour `character:42` ne doit jamais servir
    de référence CLIP à `poster:42`."""
    from core.domain.services import sketchix_scoring

    monkeypatch.setitem(sketchix_scoring.BOUNDS, "poster", (0.1, 0.9))
    cache.set("sketchix_ref_character_42", [9.0, 9.0], 60)
    _set_settings(room, style="poster")
    client, user = player
    _bind(room, user)
    assert _post(client).status_code == 200
    scoring.reference_vector.assert_called_once()
    assert scoring.score_drawing.call_args.args[2] == [1.0, 0.0]
