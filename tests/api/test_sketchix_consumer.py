"""SketchixConsumer piloté directement, I/O mockées (comme test_codemanga_consumer).

Vérifie le protocole ET les règles : hôte seul sur réglages/démarrage, tirage
sans doublon, `submit_guest` ne pose jamais de score, agrégation des clés de
statut/vignette, bascule results quand tous ont soumis, refresh_state."""

import json
from unittest.mock import AsyncMock, MagicMock

import pytest
from animetix.consumers import sketchix as sx
from core.domain.services import sketchix_room as sr

pytestmark = pytest.mark.asyncio


def _consumer(code="abc", cid="cid-host", channel="chan-host", user=None):
    c = sx.SketchixConsumer()
    c.room_code = code.upper()
    c.room_group_name = sr.group_name(code)
    c.cid = cid
    c.channel_name = channel
    c.scope = {
        "url_route": {"kwargs": {"room_code": code}},
        "query_string": f"cid={cid}".encode(),
        "user": user,
    }
    c.send = AsyncMock()
    c.accept = AsyncMock()
    c.channel_layer = AsyncMock()
    return c


@pytest.fixture
def store(mocker):
    data = {}

    async def _get(key):
        return data.get(key)

    async def _set(key, value, timeout=None):
        data[key] = value

    async def _del(key):
        data.pop(key, None)

    mocker.patch.object(sx.state_adapter, "get_state", side_effect=_get)
    mocker.patch.object(sx.state_adapter, "set_state", side_effect=_set)
    mocker.patch.object(sx.state_adapter, "delete_state", side_effect=_del)
    return data


@pytest.fixture
def catalog(mocker):
    db = [{"id": i, "title": f"Chara {i}", "image": f"img{i}.png"} for i in range(30)]
    cat = MagicMock()
    cat.load_data = MagicMock(return_value={"db": db})
    container = MagicMock()
    container.core.catalog_service.return_value = cat
    mocker.patch.object(sx, "get_container", return_value=container)
    return cat


@pytest.fixture
def clock(mocker):
    now = {"t": 1000.0}
    mocker.patch.object(sx, "now", side_effect=lambda: now["t"])
    # Le filet asyncio n'est pas testé ici : on vérifie seulement qu'il est armé.
    mocker.patch.object(sx.SketchixConsumer, "_wake_at", new=AsyncMock())
    return now


def _room(host="cid-host", state="lobby"):
    room = sr.fresh_room()
    room["host"] = host
    room["state"] = state
    room["players"] = {
        host: {"name": "Host", "channel": "chan-host", "user_id": 1, "total_score": 0},
        "cid-g": {"name": "G", "channel": "chan-g", "user_id": None, "total_score": 0},
    }
    return room


async def test_connect_registers_player_with_user_id(store, clock):
    user = MagicMock(is_authenticated=True, id=7)
    c = _consumer(user=user)
    await c.connect()
    room = store[sr.room_key("ABC")]
    assert room["host"] == "cid-host"
    assert room["players"]["cid-host"]["user_id"] == 7
    assert room["players"]["cid-host"]["total_score"] == 0
    c.accept.assert_awaited_once()


async def test_connect_anonymous_has_no_user_id(store, clock):
    c = _consumer(user=MagicMock(is_authenticated=False))
    await c.connect()
    assert store[sr.room_key("ABC")]["players"]["cid-host"]["user_id"] is None


async def test_connect_caps_room_code_to_eight_chars(store, clock):
    """Même plafond que la vue REST : un code long ne doit pas ouvrir un
    salon que `/score/` ne retrouverait jamais."""
    c = _consumer(code="abcdefghijkl")
    await c.connect()
    assert c.room_code == "ABCDEFGH"
    assert c.room_group_name == sr.group_name("ABCDEFGH")
    assert sr.room_key("ABCDEFGH") in store


async def test_connect_into_drawing_room_arms_the_clock(store, clock):
    """Le filet meurt avec le consumer qui l'a armé : un refresh de l'hôte ou
    un joueur tardif doit en réarmer un sur l'échéance courante."""
    room = _room(state="drawing")
    room["round"] = sr.new_round(
        1, {"title": "T", "image": "i", "external_id": "1"}, 1000.0, 60
    )
    store[sr.room_key("ABC")] = room
    await _consumer(cid="cid-late", channel="chan-late").connect()
    sx.SketchixConsumer._wake_at.assert_called_once_with(1060.0)


async def test_connect_into_scoring_room_arms_the_scoring_deadline(store, clock):
    room = _room(state="scoring")
    room["round"] = sr.new_round(
        1, {"title": "T", "image": "i", "external_id": "1"}, 940.0, 60
    )
    room["round"]["scoring_since"] = 1000.0
    store[sr.room_key("ABC")] = room
    clock["t"] = 1005.0
    await _consumer().connect()
    sx.SketchixConsumer._wake_at.assert_called_once_with(1000.0 + sr.SCORING_SECONDS)


async def test_connect_into_lobby_arms_nothing(store, clock):
    store[sr.room_key("ABC")] = _room()
    await _consumer().connect()
    sx.SketchixConsumer._wake_at.assert_not_called()


async def test_only_host_changes_settings(store, clock):
    store[sr.room_key("ABC")] = _room()
    g = _consumer(cid="cid-g", channel="chan-g")
    await g.receive(json.dumps({"action": "set_settings", "rounds": 5}))
    assert store[sr.room_key("ABC")]["settings"]["rounds"] == 3
    h = _consumer()
    await h.receive(
        json.dumps({"action": "set_settings", "rounds": 5, "round_seconds": 90})
    )
    assert store[sr.room_key("ABC")]["settings"] == {
        "difficulty": "Normal",
        "round_seconds": 90,
        "rounds": 5,
        "mode": "ai",
        "style": "character",
        "hardcore": False,
    }


async def test_start_round_draws_character_and_arms_clock(store, clock, catalog):
    store[sr.room_key("ABC")] = _room()
    h = _consumer()
    await h.receive(json.dumps({"action": "start_round"}))
    room = store[sr.room_key("ABC")]
    assert room["state"] == "drawing"
    assert room["round"]["index"] == 1
    assert room["round"]["ends_at"] == 1000.0 + 60
    assert set(room["round"]["subject"]) == {"title", "image", "external_id"}
    sx.SketchixConsumer._wake_at.assert_called_once_with(1060.0)


async def test_start_round_excludes_already_played_titles(store, clock, catalog):
    room = _room(state="results")
    room["history"] = [
        {
            "subject": {"title": f"Chara {i}", "image": "", "external_id": str(i)},
            "ranking": [],
        }
        for i in range(29)
    ]
    room["settings"]["rounds"] = 5
    room["round"] = sr.new_round(1, room["history"][0]["subject"], 0, 60)
    store[sr.room_key("ABC")] = room
    await _consumer().receive(json.dumps({"action": "start_round"}))
    assert store[sr.room_key("ABC")]["round"]["subject"]["title"] == "Chara 29"
    assert store[sr.room_key("ABC")]["round"]["index"] == 2


async def test_guest_cannot_start_round(store, clock, catalog):
    store[sr.room_key("ABC")] = _room()
    await _consumer(cid="cid-g", channel="chan-g").receive(
        json.dumps({"action": "start_round"})
    )
    assert store[sr.room_key("ABC")]["state"] == "lobby"


async def test_submit_guest_writes_status_key_without_score(store, clock):
    room = _room(state="drawing")
    room["round"] = sr.new_round(
        1, {"title": "T", "image": "i", "external_id": "1"}, 940.0, 60
    )
    store[sr.room_key("ABC")] = room
    clock["t"] = 1001.0
    g = _consumer(cid="cid-g", channel="chan-g")
    await g.receive(
        json.dumps(
            {
                "action": "submit_guest",
                "thumbnail": "data:image/jpeg;base64,AAAA",
                "score": 100,
            }
        )
    )
    status = store[sr.status_key("ABC", 1, "cid-g")]
    assert status == {
        "status": "guest",
        "score": None,
        "raw": None,
        "recognized_rank": None,
    }
    assert store[sr.thumb_key("ABC", 1, "cid-g")] == "data:image/jpeg;base64,AAAA"


async def test_submit_guest_rejected_too_early_or_too_big(store, clock):
    room = _room(state="drawing")
    room["round"] = sr.new_round(
        1, {"title": "T", "image": "i", "external_id": "1"}, 1000.0, 60
    )
    store[sr.room_key("ABC")] = room
    g = _consumer(cid="cid-g", channel="chan-g")
    valid = "data:image/jpeg;base64,AAAA"
    await g.receive(json.dumps({"action": "submit_guest", "thumbnail": valid}))
    assert sr.status_key("ABC", 1, "cid-g") not in store
    clock["t"] = 1061.0
    too_big = "data:image/jpeg;base64," + "A" * sr.THUMBNAIL_MAX_BYTES
    await g.receive(json.dumps({"action": "submit_guest", "thumbnail": too_big}))
    assert sr.thumb_key("ABC", 1, "cid-g") not in store


async def test_thumbnail_must_be_a_jpeg_data_url(store, clock):
    """La vignette est rendue dans un <img> chez tous les joueurs : une URL
    externe ou un SVG ne doivent jamais entrer dans le salon."""
    room = _room(state="scoring")
    room["round"] = sr.new_round(
        1, {"title": "T", "image": "i", "external_id": "1"}, 940.0, 60
    )
    room["round"]["scoring_since"] = 1000.0
    store[sr.room_key("ABC")] = room
    g = _consumer(cid="cid-g", channel="chan-g")
    for bad in ("https://evil/x.jpg", "data:image/svg+xml;base64,AAAA", "x", ""):
        await g.receive(json.dumps({"action": "thumbnail", "thumbnail": bad}))
        assert sr.thumb_key("ABC", 1, "cid-g") not in store, bad
    await g.receive(
        json.dumps({"action": "thumbnail", "thumbnail": "data:image/jpeg;base64,AAAA"})
    )
    assert store[sr.thumb_key("ABC", 1, "cid-g")] == "data:image/jpeg;base64,AAAA"


async def test_thumbnail_after_scored_is_refused(store, clock):
    """Un dessin déjà noté est figé : ni sa vignette ni son statut ne bougent
    (`submit_guest` ne peut pas effacer une note payée)."""
    room = _room(state="scoring")
    room["round"] = sr.new_round(
        1, {"title": "T", "image": "i", "external_id": "1"}, 940.0, 60
    )
    room["round"]["scoring_since"] = 1000.0
    store[sr.room_key("ABC")] = room
    store[sr.thumb_key("ABC", 1, "cid-host")] = "data:image/jpeg;base64,ORIG"
    scored = {"status": "scored", "score": 80, "raw": 0.7, "recognized_rank": 1}
    store[sr.status_key("ABC", 1, "cid-host")] = dict(scored)
    h = _consumer()
    await h.receive(
        json.dumps({"action": "thumbnail", "thumbnail": "data:image/jpeg;base64,NEW"})
    )
    assert store[sr.thumb_key("ABC", 1, "cid-host")] == "data:image/jpeg;base64,ORIG"
    await h.receive(
        json.dumps(
            {"action": "submit_guest", "thumbnail": "data:image/jpeg;base64,NEW"}
        )
    )
    assert store[sr.thumb_key("ABC", 1, "cid-host")] == "data:image/jpeg;base64,ORIG"
    assert store[sr.status_key("ABC", 1, "cid-host")] == scored


async def test_tick_moves_to_scoring_then_results_when_all_terminal(store, clock):
    room = _room(state="drawing")
    room["round"] = sr.new_round(
        1, {"title": "T", "image": "i", "external_id": "1"}, 940.0, 60
    )
    store[sr.room_key("ABC")] = room
    store[sr.status_key("ABC", 1, "cid-host")] = {
        "status": "scored",
        "score": 80,
        "raw": 0.7,
        "recognized_rank": 1,
    }
    store[sr.status_key("ABC", 1, "cid-g")] = {
        "status": "guest",
        "score": None,
        "raw": None,
        "recognized_rank": None,
    }
    clock["t"] = 1000.5
    await _consumer().receive(json.dumps({"action": "tick"}))
    room = store[sr.room_key("ABC")]
    assert room["state"] == "results"
    assert room["players"]["cid-host"]["total_score"] == 80


async def test_broadcast_sends_public_state_with_my_id(store, clock):
    room = _room(state="lobby")
    store[sr.room_key("ABC")] = room
    c = _consumer()
    await c.broadcast_state()
    calls = c.channel_layer.send.await_args_list
    assert len(calls) == 2
    msg = calls[0].args[1]["message"]
    assert msg["type"] == "state" and msg["my_id"] == "cid-host"
    assert "channel" not in json.dumps(msg["room"]["players"])


async def test_refresh_state_event_rebroadcasts(store, clock, mocker):
    store[sr.room_key("ABC")] = _room()
    c = _consumer()
    mocker.patch.object(c, "broadcast_state", AsyncMock())
    await c.refresh_state({"type": "refresh_state"})
    c.broadcast_state.assert_awaited_once()


async def test_refresh_state_from_non_host_does_not_rebroadcast(store, clock, mocker):
    store[sr.room_key("ABC")] = _room()
    c = _consumer(cid="cid-g", channel="chan-g")
    mocker.patch.object(c, "broadcast_state", AsyncMock())
    await c.refresh_state({"type": "refresh_state"})
    c.broadcast_state.assert_not_awaited()


async def test_back_to_lobby_resets_scores_keeps_names(store, clock):
    room = _room(state="final")
    room["players"]["cid-host"]["total_score"] = 150
    room["history"] = [{"subject": {}, "ranking": []}]
    store[sr.room_key("ABC")] = room
    await _consumer().receive(json.dumps({"action": "back_to_lobby"}))
    room = store[sr.room_key("ABC")]
    assert room["state"] == "lobby" and room["history"] == [] and room["round"] is None
    assert room["players"]["cid-host"] == {
        "name": "Host",
        "channel": "chan-host",
        "user_id": 1,
        "total_score": 0,
    }


async def test_disconnect_removes_player_and_deletes_empty_room(store, clock):
    room = sr.fresh_room()
    room["host"] = "cid-host"
    room["players"] = {
        "cid-host": {
            "name": "H",
            "channel": "chan-host",
            "user_id": None,
            "total_score": 0,
        }
    }
    store[sr.room_key("ABC")] = room
    await _consumer().disconnect(1000)
    assert sr.room_key("ABC") not in store


async def test_disconnect_reassigns_host_to_remaining_player(store, clock, mocker):
    store[sr.room_key("ABC")] = _room()
    c = _consumer()
    mocker.patch.object(c, "broadcast_state", AsyncMock())
    await c.disconnect(1000)
    room = store[sr.room_key("ABC")]
    assert room["host"] == "cid-g"
    assert "cid-host" not in room["players"]
    c.broadcast_state.assert_awaited_once()


async def test_disconnect_of_last_pending_player_finishes_the_round(store, clock):
    """Un `pending` qui quitte pendant `scoring` ne retient plus la manche :
    le chrono est réévalué sur les joueurs présents avant la rediffusion."""
    room = _room(state="scoring")
    room["round"] = sr.new_round(
        1, {"title": "T", "image": "i", "external_id": "1"}, 940.0, 60
    )
    room["round"]["scoring_since"] = 1000.0
    store[sr.room_key("ABC")] = room
    store[sr.status_key("ABC", 1, "cid-host")] = {
        "status": "scored",
        "score": 80,
        "raw": 0.7,
        "recognized_rank": 1,
    }
    clock["t"] = 1002.0  # bien avant les 20 s : seul le départ termine
    await _consumer(cid="cid-g", channel="chan-g").disconnect(1000)
    room = store[sr.room_key("ABC")]
    assert "cid-g" not in room["players"]
    assert room["state"] == "results"
    assert room["players"]["cid-host"]["total_score"] == 80
    assert [r["cid"] for r in room["history"][0]["ranking"]] == ["cid-host"]


async def test_wake_at_rearms_on_the_next_future_deadline(store, mocker):
    """Le filet ne doit jamais se réarmer sur un instant passé (boucle à vide
    pendant qu'un slot en vol retient la manche) : après les 20 s, c'est le
    plafond dur, puis plus rien."""
    now = {"t": 1000.0 + sr.SCORING_SECONDS}
    mocker.patch.object(sx, "now", side_effect=lambda: now["t"])
    mocker.patch.object(sx.asyncio, "sleep", new=AsyncMock())
    room = _room(state="scoring")
    room["round"] = sr.new_round(
        1, {"title": "T", "image": "i", "external_id": "1"}, 940.0, 60
    )
    room["round"]["scoring_since"] = 1000.0
    store[sr.room_key("ABC")] = room
    store[sr.status_key("ABC", 1, "cid-host")] = {
        "status": "pending",
        "inflight_since": 1001.0,
        "score": None,
        "raw": None,
        "recognized_rank": None,
    }
    store[sr.status_key("ABC", 1, "cid-g")] = {"status": "guest", "score": None}
    c = _consumer()
    armed = []
    mocker.patch.object(c, "_arm_wake", side_effect=armed.append)
    await c._wake_at(1000.0 + sr.SCORING_SECONDS)
    assert store[sr.room_key("ABC")]["state"] == "scoring"  # slot en vol
    assert armed == [1000.0 + sr.SCORING_HARD_CAP_SECONDS]
    now["t"] = 1000.0 + sr.SCORING_HARD_CAP_SECONDS
    await c._wake_at(now["t"])
    assert store[sr.room_key("ABC")]["state"] == "results"
    assert armed == [1000.0 + sr.SCORING_HARD_CAP_SECONDS]  # rien de plus
