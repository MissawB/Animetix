"""SketchixConsumer piloté directement, I/O mockées (comme test_codemanga_consumer).

Vérifie le protocole ET les règles : hôte seul sur réglages/démarrage, tirage
sans doublon, `submit_guest` ne pose jamais de score, agrégation des clés de
statut/vignette, bascule results quand tous ont soumis, refresh_state."""

import io
import json
from unittest.mock import AsyncMock, MagicMock

import pytest
from animetix.consumers import sketchix as sx
from core.domain.services import sketchix_room as sr
from PIL import Image

pytestmark = pytest.mark.asyncio

SYSTEM_FALLBACK = "Hardcore indisponible pour ce sujet, manche normale."


def _jpeg_bytes(size=(64, 48)) -> bytes:
    """Un vrai JPEG minuscule : `apply_hardcore` doit pouvoir l'ouvrir."""
    buf = io.BytesIO()
    Image.new("RGB", size, (200, 40, 90)).save(buf, format="JPEG")
    return buf.getvalue()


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
    """Catalogue factice : `Character` et `Anime` ont chacun 30 fiches, le
    style choisi décide de la table tirée."""
    tables = {
        "Character": [
            {"id": i, "title": f"Chara {i}", "image": f"img{i}.png"} for i in range(30)
        ],
        "Anime": [
            {"id": 100 + i, "title": f"Anime {i}", "image": f"poster{i}.jpg"}
            for i in range(30)
        ],
    }
    cat = MagicMock()
    cat.load_data = MagicMock(side_effect=lambda name: {"db": tables.get(name, [])})
    container = MagicMock()
    container.core.catalog_service.return_value = cat
    mocker.patch.object(sx, "get_container", return_value=container)
    return cat


@pytest.fixture
def manga_pool(mocker):
    """`SketchixSubject.pool` patché : pas de base, des sujets en mémoire."""
    subjects = []
    for i in range(5):
        s = MagicMock()
        s.title = f"Manga {i}"
        s.external_id = str(500 + i)
        s.caption = f"Case {i}"
        s.image.url = f"https://storage/sketchix/manga/s{i}.jpg?sig=x"
        s.image.name = f"sketchix/manga/s{i}.jpg"
        subjects.append(s)
    return mocker.patch.object(sx.SketchixSubject, "pool", return_value=subjects)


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


def _voting_room(voting_until=1030.0):
    """Salon en mode libre, phase de vote ouverte, trois joueurs présents."""
    room = _room(state="voting")
    room["players"]["cid-g2"] = {
        "name": "G2",
        "channel": "chan-g2",
        "user_id": None,
        "total_score": 0,
    }
    room["settings"]["mode"] = "free"
    room["round"] = sr.new_round(
        1,
        {"kind": "character", "title": "T", "image": "i", "external_id": "1"},
        900.0,
        60,
    )
    room["round"]["scoring_since"] = 965.0
    room["round"]["voting_until"] = voting_until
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


async def test_only_host_changes_settings(store, clock, mocker):
    from core.domain.services import sketchix_scoring

    # Ce test porte sur QUI peut régler le salon, pas sur la calibration :
    # on rend l'échelle photo à `character` pour que le mode IA reste tel quel.
    mocker.patch.dict(
        sketchix_scoring.BOUNDS, {"character": sketchix_scoring._CHARACTER_BOUNDS}
    )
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
    assert set(room["round"]["subject"]) == {"kind", "title", "image", "external_id"}
    assert room["round"]["subject"]["kind"] == "character"
    assert room["round"]["subject"]["title"].startswith("Chara ")
    sx.SketchixConsumer._wake_at.assert_called_once_with(1060.0)


async def test_start_round_poster_draws_from_anime_catalog(store, clock, catalog):
    """Style `poster` : la jaquette vient du catalogue `Anime`, mêmes règles
    (titre, image, id) et `kind == "poster"` pour que la vue note en CLIP."""
    room = _room()
    room["settings"]["style"] = "poster"
    store[sr.room_key("ABC")] = room
    await _consumer().receive(json.dumps({"action": "start_round"}))
    subject = store[sr.room_key("ABC")]["round"]["subject"]
    assert subject["kind"] == "poster"
    assert subject["title"].startswith("Anime ")
    assert subject["image"].startswith("poster")
    assert subject["external_id"].startswith("1")
    assert "Anime" in [c.args[0] for c in catalog.load_data.call_args_list]


async def test_start_round_manga_draws_from_subject_pool(
    store, clock, catalog, manga_pool
):
    """Style `manga` : la case vient de `SketchixSubject.pool`, avec la
    référence storage (`image_ref`) pour la vue et la légende comme indice."""
    room = _room(state="results")
    room["settings"]["style"] = "manga"
    room["settings"]["rounds"] = 3
    room["history"] = [
        {"subject": {"kind": "manga", "title": "Manga 9"}, "ranking": []}
    ]
    room["round"] = sr.new_round(1, room["history"][0]["subject"], 0, 60)
    store[sr.room_key("ABC")] = room
    await _consumer().receive(json.dumps({"action": "start_round"}))
    subject = store[sr.room_key("ABC")]["round"]["subject"]
    assert subject["kind"] == "manga"
    assert subject["title"].startswith("Manga ")
    assert subject["image"].startswith("https://storage/sketchix/manga/")
    assert subject["image_ref"].startswith("sketchix/manga/")
    assert subject["caption"].startswith("Case ")
    assert subject["external_id"].startswith("50")
    manga_pool.assert_called_once_with(
        "manga", sr.DIFFICULTY_LIMITS["Normal"], {"Manga 9"}
    )
    assert "Character" not in [c.args[0] for c in catalog.load_data.call_args_list]


async def test_start_round_manga_with_empty_pool_stays_put_and_says_so(
    store, clock, catalog, manga_pool
):
    """Pool vide : pas de manche, et le salon reçoit un message système —
    un bouton « Lancer » muet serait pris pour un bug."""
    manga_pool.return_value = []
    room = _room()
    room["settings"]["style"] = "manga"
    store[sr.room_key("ABC")] = room
    await _consumer().receive(json.dumps({"action": "start_round"}))
    room = store[sr.room_key("ABC")]
    assert room["state"] == "lobby" and room["round"] is None
    assert room["messages"] == [{"user": "système", "text": sx.EMPTY_POOL_TEXT}]
    sx.SketchixConsumer._wake_at.assert_not_called()


async def test_empty_pool_message_is_capped_at_100(store, clock, catalog, manga_pool):
    manga_pool.return_value = []
    room = _room()
    room["settings"]["style"] = "manga"
    room["messages"] = [{"user": "x", "text": str(i)} for i in range(100)]
    store[sr.room_key("ABC")] = room
    await _consumer().receive(json.dumps({"action": "start_round"}))
    msgs = store[sr.room_key("ABC")]["messages"]
    assert len(msgs) == 100 and msgs[-1]["text"] == sx.EMPTY_POOL_TEXT


# ── couplage mode/style côté serveur (spec §5) ────────────────────────────


async def test_set_settings_forces_free_mode_on_an_uncalibrated_style(
    store, clock, mocker
):
    from core.domain.services import sketchix_scoring

    # Le « retour sur un style calibré » de la fin exige qu'un style le soit :
    # échelle photo rendue à `character` pour ce test seulement.
    mocker.patch.dict(
        sketchix_scoring.BOUNDS, {"character": sketchix_scoring._CHARACTER_BOUNDS}
    )
    """Le front grise « IA » sur un style non calibré ; un client qui passe
    outre est ramené en gratuit par le serveur, sans quoi chaque dessin
    finirait en 409 à la vue de score."""
    store[sr.room_key("ABC")] = _room()
    await _consumer().receive(
        json.dumps({"action": "set_settings", "mode": "ai", "style": "poster"})
    )
    s = store[sr.room_key("ABC")]["settings"]
    assert s["style"] == "poster" and s["mode"] == "free"
    # Retour sur un style calibré : le mode IA redevient acceptable.
    await _consumer().receive(
        json.dumps({"action": "set_settings", "mode": "ai", "style": "character"})
    )
    s = store[sr.room_key("ABC")]["settings"]
    assert s["style"] == "character" and s["mode"] == "ai"


async def test_set_settings_keeps_ai_when_style_is_calibrated(store, clock, mocker):
    from core.domain.services import sketchix_scoring

    mocker.patch.dict(sketchix_scoring.BOUNDS, {"poster": (0.2, 0.7)})
    store[sr.room_key("ABC")] = _room()
    await _consumer().receive(
        json.dumps({"action": "set_settings", "mode": "ai", "style": "poster"})
    )
    assert store[sr.room_key("ABC")]["settings"]["mode"] == "ai"


async def test_start_round_forces_free_mode_on_an_uncalibrated_style(
    store, clock, catalog
):
    """Un salon dont les réglages n'ont jamais traversé `set_settings` (cache
    v1, table des bornes changée) est recontrôlé au départ de la manche."""
    room = _room()
    room["settings"].update({"mode": "ai", "style": "poster"})
    store[sr.room_key("ABC")] = room
    await _consumer().receive(json.dumps({"action": "start_round"}))
    room = store[sr.room_key("ABC")]
    assert room["state"] == "drawing"
    assert room["settings"]["mode"] == "free"
    assert room["round"]["subject"]["kind"] == "poster"


# ── rejouer dans le même salon : les clés sont scopées par partie ──────────


def _terminal(status="guest"):
    return {"status": status, "score": None, "raw": None, "recognized_rank": None}


async def test_replay_after_back_to_lobby_starts_from_a_clean_slate(
    store, clock, catalog
):
    """Partie 1 : manche 1 jouée par tous (statuts + vignettes + votes en
    cache, TTL 3600 s). `back_to_lobby` puis `start_round` : la manche 1 de
    la partie 2 ne doit relire AUCUNE de ces clés — sinon elle se clôt à
    l'instant, refuse les vignettes et personne ne peut voter."""
    room = _room(state="final")
    room["settings"].update({"mode": "free", "rounds": 1})
    room["round"] = sr.new_round(
        1,
        {"kind": "character", "title": "T", "image": "i", "external_id": "1"},
        900.0,
        60,
    )
    room["history"] = [{"subject": room["round"]["subject"], "ranking": []}]
    store[sr.room_key("ABC")] = room
    for cid in ("cid-host", "cid-g"):
        store[sr.status_key("ABC", 0, 1, cid)] = _terminal()
        store[sr.thumb_key("ABC", 0, 1, cid)] = "data:image/jpeg;base64,OLD"
    store[sr.vote_key("ABC", 0, 1, "cid-host")] = "cid-g"
    store[sr.vote_key("ABC", 0, 1, "cid-g")] = "cid-host"

    h = _consumer()
    await h.receive(json.dumps({"action": "back_to_lobby"}))
    assert store[sr.room_key("ABC")]["epoch"] == 1
    await h.receive(json.dumps({"action": "start_round"}))
    room = store[sr.room_key("ABC")]
    assert room["state"] == "drawing" and room["round"]["index"] == 1

    subs = await h.load_submissions(room)
    assert {c: s["status"] for c, s in subs.items()} == {
        "cid-host": "pending",
        "cid-g": "pending",
    }
    assert all(s["thumbnail"] is None for s in subs.values())
    assert await h.load_votes(room) == {}

    # Une vignette de la nouvelle partie est acceptée et vit dans sa propre clé.
    clock["t"] = room["round"]["ends_at"] - 1
    await h.receive(
        json.dumps({"action": "thumbnail", "thumbnail": "data:image/jpeg;base64,NEW"})
    )
    assert store[sr.thumb_key("ABC", 1, 1, "cid-host")] == "data:image/jpeg;base64,NEW"
    assert store[sr.thumb_key("ABC", 0, 1, "cid-host")] == "data:image/jpeg;base64,OLD"
    # Et la manche n'a pas été close par les statuts terminaux de la partie 1.
    assert store[sr.room_key("ABC")]["state"] == "drawing"


async def test_replay_submit_guest_and_vote_use_the_new_epoch(store, clock, catalog):
    room = _room(state="drawing")
    room["epoch"] = 3
    room["settings"]["mode"] = "free"
    room["round"] = sr.new_round(
        1,
        {"kind": "character", "title": "T", "image": "i", "external_id": "1"},
        940.0,
        60,
    )
    store[sr.room_key("ABC")] = room
    clock["t"] = 1001.0
    await _consumer(cid="cid-g", channel="chan-g").receive(
        json.dumps({"action": "submit_guest", "thumbnail": "data:image/jpeg;base64,A"})
    )
    assert store[sr.status_key("ABC", 3, 1, "cid-g")]["status"] == "guest"
    assert sr.status_key("ABC", 0, 1, "cid-g") not in store
    room = store[sr.room_key("ABC")]
    room["state"], room["round"]["voting_until"] = "voting", 1100.0
    store[sr.room_key("ABC")] = room
    await _consumer().receive(json.dumps({"action": "vote", "cid": "cid-g"}))
    assert store[sr.vote_key("ABC", 3, 1, "cid-host")] == "cid-g"
    assert sr.vote_key("ABC", 0, 1, "cid-host") not in store


async def test_hardcore_filters_the_subject_image(store, clock, catalog, mocker):
    """Hardcore : l'image montrée est une data-URL JPEG filtrée, l'original
    reste une URL (jamais une data-URL) et les filtres sont nommés."""
    fetch = mocker.patch.object(sx, "fetch_bytes", return_value=_jpeg_bytes())
    room = _room()
    room["settings"]["hardcore"] = True
    store[sr.room_key("ABC")] = room
    await _consumer().receive(json.dumps({"action": "start_round"}))
    room = store[sr.room_key("ABC")]
    subject = room["round"]["subject"]
    assert room["state"] == "drawing"
    assert subject["image"].startswith("data:image/jpeg;base64,")
    assert subject["original_image"].startswith("img")
    assert subject["original_image"].endswith(".png")
    assert subject["filters"] and all(isinstance(f, str) for f in subject["filters"])
    fetch.assert_called_once_with(subject["original_image"])
    assert room["messages"] == []


async def test_hardcore_manga_reads_the_storage_not_the_url(
    store, clock, catalog, manga_pool, mocker
):
    """Une case manga vit sur le bucket privé : on lit le storage par
    `image_ref`, sans passer par l'URL signée."""
    fetch = mocker.patch.object(sx, "fetch_bytes", side_effect=AssertionError)
    read = mocker.patch.object(sx, "read_storage", return_value=_jpeg_bytes())
    room = _room()
    room["settings"].update({"style": "manga", "hardcore": True})
    store[sr.room_key("ABC")] = room
    await _consumer().receive(json.dumps({"action": "start_round"}))
    subject = store[sr.room_key("ABC")]["round"]["subject"]
    assert subject["image"].startswith("data:image/jpeg;base64,")
    assert subject["original_image"].startswith("https://storage/")
    assert subject["image_ref"].startswith("sketchix/manga/")
    read.assert_called_once_with(subject["image_ref"])
    fetch.assert_not_called()


async def test_hardcore_is_reproducible_per_room_and_round(
    store, clock, catalog, mocker
):
    """Même salon, même manche → mêmes filtres (graine `code:index`)."""
    mocker.patch.object(sx, "fetch_bytes", return_value=_jpeg_bytes())
    filters = []
    for _ in range(2):
        room = _room()
        room["settings"]["hardcore"] = True
        store[sr.room_key("ABC")] = room
        await _consumer().receive(json.dumps({"action": "start_round"}))
        filters.append(store[sr.room_key("ABC")]["round"]["subject"]["filters"])
    assert filters[0] == filters[1]


async def test_hardcore_falls_back_to_a_plain_round_when_original_unreadable(
    store, clock, catalog, mocker
):
    """URL morte ou image corrompue : la manche part SANS hardcore, avec un
    message système — jamais une manche vide, jamais de data-URL vide."""
    mocker.patch.object(sx, "fetch_bytes", side_effect=RuntimeError("404"))
    room = _room()
    room["settings"]["hardcore"] = True
    store[sr.room_key("ABC")] = room
    await _consumer().receive(json.dumps({"action": "start_round"}))
    room = store[sr.room_key("ABC")]
    subject = room["round"]["subject"]
    assert room["state"] == "drawing"
    assert set(subject) == {"kind", "title", "image", "external_id"}
    assert subject["image"].startswith("img")
    assert room["messages"] == [{"user": "système", "text": SYSTEM_FALLBACK}]


async def test_hardcore_fallback_when_bytes_are_not_an_image(
    store, clock, catalog, mocker
):
    mocker.patch.object(sx, "fetch_bytes", return_value=b"<html>not found</html>")
    room = _room()
    room["settings"]["hardcore"] = True
    store[sr.room_key("ABC")] = room
    await _consumer().receive(json.dumps({"action": "start_round"}))
    subject = store[sr.room_key("ABC")]["round"]["subject"]
    assert "original_image" not in subject and "filters" not in subject
    assert store[sr.room_key("ABC")]["messages"][-1]["text"] == SYSTEM_FALLBACK


async def test_hardcore_latency_does_not_shorten_the_drawing_window(
    store, clock, catalog, mocker
):
    """Le téléchargement + PIL peuvent prendre des secondes : la manche part
    à l'instant où le sujet est PRÊT, pas à celui où `start_round` a été
    reçu — sinon `ends_at` serait déjà entamé."""

    def slow_fetch(url):
        clock["t"] += 10.0  # 10 s de latence de durcissement
        return _jpeg_bytes()

    mocker.patch.object(sx, "fetch_bytes", side_effect=slow_fetch)
    room = _room()
    room["settings"]["hardcore"] = True
    store[sr.room_key("ABC")] = room
    await _consumer().receive(json.dumps({"action": "start_round"}))
    rnd = store[sr.room_key("ABC")]["round"]
    assert rnd["started_at"] == 1010.0
    assert rnd["ends_at"] == 1010.0 + 60
    sx.SketchixConsumer._wake_at.assert_called_once_with(1070.0)


async def test_hardcore_off_never_touches_the_network(store, clock, catalog, mocker):
    fetch = mocker.patch.object(sx, "fetch_bytes", side_effect=AssertionError)
    store[sr.room_key("ABC")] = _room()
    await _consumer().receive(json.dumps({"action": "start_round"}))
    fetch.assert_not_called()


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
    status = store[sr.status_key("ABC", 0, 1, "cid-g")]
    assert status == {
        "status": "guest",
        "score": None,
        "raw": None,
        "recognized_rank": None,
    }
    assert store[sr.thumb_key("ABC", 0, 1, "cid-g")] == "data:image/jpeg;base64,AAAA"


async def test_submit_guest_rejected_too_early_or_too_big(store, clock):
    room = _room(state="drawing")
    room["round"] = sr.new_round(
        1, {"title": "T", "image": "i", "external_id": "1"}, 1000.0, 60
    )
    store[sr.room_key("ABC")] = room
    g = _consumer(cid="cid-g", channel="chan-g")
    valid = "data:image/jpeg;base64,AAAA"
    await g.receive(json.dumps({"action": "submit_guest", "thumbnail": valid}))
    assert sr.status_key("ABC", 0, 1, "cid-g") not in store
    clock["t"] = 1061.0
    too_big = "data:image/jpeg;base64," + "A" * sr.THUMBNAIL_MAX_BYTES
    await g.receive(json.dumps({"action": "submit_guest", "thumbnail": too_big}))
    assert sr.thumb_key("ABC", 0, 1, "cid-g") not in store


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
        assert sr.thumb_key("ABC", 0, 1, "cid-g") not in store, bad
    await g.receive(
        json.dumps({"action": "thumbnail", "thumbnail": "data:image/jpeg;base64,AAAA"})
    )
    assert store[sr.thumb_key("ABC", 0, 1, "cid-g")] == "data:image/jpeg;base64,AAAA"


async def test_thumbnail_after_scored_is_refused(store, clock):
    """Un dessin déjà noté est figé : ni sa vignette ni son statut ne bougent
    (`submit_guest` ne peut pas effacer une note payée)."""
    room = _room(state="scoring")
    room["round"] = sr.new_round(
        1, {"title": "T", "image": "i", "external_id": "1"}, 940.0, 60
    )
    room["round"]["scoring_since"] = 1000.0
    store[sr.room_key("ABC")] = room
    store[sr.thumb_key("ABC", 0, 1, "cid-host")] = "data:image/jpeg;base64,ORIG"
    scored = {"status": "scored", "score": 80, "raw": 0.7, "recognized_rank": 1}
    store[sr.status_key("ABC", 0, 1, "cid-host")] = dict(scored)
    h = _consumer()
    await h.receive(
        json.dumps({"action": "thumbnail", "thumbnail": "data:image/jpeg;base64,NEW"})
    )
    assert store[sr.thumb_key("ABC", 0, 1, "cid-host")] == "data:image/jpeg;base64,ORIG"
    await h.receive(
        json.dumps(
            {"action": "submit_guest", "thumbnail": "data:image/jpeg;base64,NEW"}
        )
    )
    assert store[sr.thumb_key("ABC", 0, 1, "cid-host")] == "data:image/jpeg;base64,ORIG"
    assert store[sr.status_key("ABC", 0, 1, "cid-host")] == scored


async def test_tick_moves_to_scoring_then_results_when_all_terminal(store, clock):
    room = _room(state="drawing")
    room["round"] = sr.new_round(
        1, {"title": "T", "image": "i", "external_id": "1"}, 940.0, 60
    )
    store[sr.room_key("ABC")] = room
    store[sr.status_key("ABC", 0, 1, "cid-host")] = {
        "status": "scored",
        "score": 80,
        "raw": 0.7,
        "recognized_rank": 1,
    }
    store[sr.status_key("ABC", 0, 1, "cid-g")] = {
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
    assert msg["my_vote"] is None


# ── vote (mode libre) ──────────────────────────────────────────────────────


def _vote_keys(store):
    return {k: v for k, v in store.items() if k.startswith("sketchix_vote_")}


async def test_vote_refused_outside_voting(store, clock):
    room = _voting_room()
    room["state"] = "scoring"
    room["round"]["voting_until"] = None
    store[sr.room_key("ABC")] = room
    clock["t"] = 970.0
    await _consumer().receive(json.dumps({"action": "vote", "cid": "cid-g"}))
    assert _vote_keys(store) == {}
    # Fenêtre fermée : même en `voting`, un vote tardif est ignoré.
    room = _voting_room(voting_until=1030.0)
    store[sr.room_key("ABC")] = room
    clock["t"] = 1031.0
    await _consumer().receive(json.dumps({"action": "vote", "cid": "cid-g"}))
    assert _vote_keys(store) == {}


async def test_vote_refused_for_self_and_unknown_cid(store, clock):
    store[sr.room_key("ABC")] = _voting_room()
    clock["t"] = 1010.0
    h = _consumer()
    await h.receive(json.dumps({"action": "vote", "cid": "cid-host"}))
    await h.receive(json.dumps({"action": "vote", "cid": "cid-nobody"}))
    await h.receive(json.dumps({"action": "vote"}))
    assert _vote_keys(store) == {}
    assert store[sr.room_key("ABC")]["state"] == "voting"


async def test_vote_accepted_once_per_player_and_round(store, clock):
    """Un vote par joueur et par manche, dans SA clé (un écrivain par clé) ;
    le second est ignoré sans écraser le premier."""
    store[sr.room_key("ABC")] = _voting_room()
    clock["t"] = 1010.0
    h = _consumer()
    await h.receive(json.dumps({"action": "vote", "cid": "cid-g"}))
    assert store[sr.vote_key("ABC", 0, 1, "cid-host")] == "cid-g"
    await h.receive(json.dumps({"action": "vote", "cid": "cid-g2"}))
    assert store[sr.vote_key("ABC", 0, 1, "cid-host")] == "cid-g"
    assert _vote_keys(store) == {sr.vote_key("ABC", 0, 1, "cid-host"): "cid-g"}
    vote_writes = [
        c.args[0]
        for c in sx.state_adapter.set_state.await_args_list
        if c.args[0].startswith("sketchix_vote_")
    ]
    assert vote_writes == [sr.vote_key("ABC", 0, 1, "cid-host")]
    room = store[sr.room_key("ABC")]
    assert room["state"] == "voting"  # deux votants manquent encore


async def test_vote_ends_the_round_when_everyone_voted(store, clock):
    """Dernier vote → `results` sans attendre `voting_until` ; le score de
    chacun est son nombre de votes reçus, cumulé dans `total_score`."""
    store[sr.room_key("ABC")] = _voting_room()
    clock["t"] = 1010.0
    await _consumer().receive(json.dumps({"action": "vote", "cid": "cid-g"}))
    await _consumer(cid="cid-g2", channel="chan-g2").receive(
        json.dumps({"action": "vote", "cid": "cid-g"})
    )
    assert store[sr.room_key("ABC")]["state"] == "voting"
    await _consumer(cid="cid-g", channel="chan-g").receive(
        json.dumps({"action": "vote", "cid": "cid-host"})
    )
    room = store[sr.room_key("ABC")]
    assert room["state"] == "results"
    ranking = room["history"][0]["ranking"]
    assert [(r["cid"], r["score"]) for r in ranking] == [
        ("cid-g", 2),
        ("cid-host", 1),
        ("cid-g2", 0),
    ]
    assert room["players"]["cid-g"]["total_score"] == 2
    assert room["players"]["cid-host"]["total_score"] == 1


async def test_vote_before_voting_does_not_leak_into_the_next_phase(store, clock):
    """Un vote refusé en `scoring` n'existe pas : quand la manche entre en
    `voting`, personne n'a encore voté."""
    room = _voting_room()
    room["state"] = "scoring"
    room["round"]["voting_until"] = None
    store[sr.room_key("ABC")] = room
    clock["t"] = 970.0
    await _consumer().receive(json.dumps({"action": "vote", "cid": "cid-g"}))
    clock["t"] = 965.0 + sr.SCORING_SECONDS
    await _consumer().receive(json.dumps({"action": "tick"}))
    room = store[sr.room_key("ABC")]
    assert room["state"] == "voting"
    assert (
        room["round"]["voting_until"] == 965.0 + sr.SCORING_SECONDS + sr.VOTING_SECONDS
    )
    assert _vote_keys(store) == {}


async def test_tick_closes_voting_at_the_deadline_with_partial_votes(store, clock):
    store[sr.room_key("ABC")] = _voting_room(voting_until=1030.0)
    store[sr.vote_key("ABC", 0, 1, "cid-host")] = "cid-g"
    clock["t"] = 1030.0
    await _consumer().receive(json.dumps({"action": "tick"}))
    room = store[sr.room_key("ABC")]
    assert room["state"] == "results"
    scores = {r["cid"]: r["score"] for r in room["history"][0]["ranking"]}
    assert scores == {"cid-g": 1, "cid-host": 0, "cid-g2": 0}


async def test_broadcast_includes_my_vote_and_vote_counts(store, clock):
    store[sr.room_key("ABC")] = _voting_room()
    store[sr.vote_key("ABC", 0, 1, "cid-host")] = "cid-g"
    clock["t"] = 1010.0
    c = _consumer()
    await c.broadcast_state()
    by_channel = {
        call.args[0]: call.args[1]["message"]
        for call in c.channel_layer.send.await_args_list
    }
    assert by_channel["chan-host"]["my_vote"] == "cid-g"
    assert by_channel["chan-g"]["my_vote"] is None
    assert by_channel["chan-g2"]["my_vote"] is None
    assert by_channel["chan-host"]["room"]["round"]["votes"] == {"cid-g": 1}


async def test_connect_into_voting_room_arms_the_voting_deadline(store, clock):
    store[sr.room_key("ABC")] = _voting_room(voting_until=1030.0)
    clock["t"] = 1010.0
    await _consumer(cid="cid-late", channel="chan-late").connect()
    sx.SketchixConsumer._wake_at.assert_called_once_with(1030.0)


async def test_wake_at_closes_voting_when_everyone_voted(store, mocker):
    """Le filet lit aussi les votes : un salon où tous ont voté mais dont le
    dernier consumer est parti se termine au réveil, pas au plafond."""
    now = {"t": 1010.0}
    mocker.patch.object(sx, "now", side_effect=lambda: now["t"])
    mocker.patch.object(sx.asyncio, "sleep", new=AsyncMock())
    store[sr.room_key("ABC")] = _voting_room(voting_until=1030.0)
    for voter, voted in (
        ("cid-host", "cid-g"),
        ("cid-g", "cid-host"),
        ("cid-g2", "cid-g"),
    ):
        store[sr.vote_key("ABC", 0, 1, voter)] = voted
    c = _consumer()
    armed = []
    mocker.patch.object(c, "_arm_wake", side_effect=armed.append)
    await c._wake_at(1010.0)
    assert store[sr.room_key("ABC")]["state"] == "results"
    assert armed == []


async def test_disconnect_of_last_missing_voter_closes_the_vote(store, clock):
    """Le votant manquant qui s'en va ne retient plus le vote."""
    store[sr.room_key("ABC")] = _voting_room(voting_until=1030.0)
    store[sr.vote_key("ABC", 0, 1, "cid-host")] = "cid-g"
    store[sr.vote_key("ABC", 0, 1, "cid-g")] = "cid-host"
    clock["t"] = 1010.0
    await _consumer(cid="cid-g2", channel="chan-g2").disconnect(1000)
    room = store[sr.room_key("ABC")]
    assert "cid-g2" not in room["players"]
    assert room["state"] == "results"
    assert {r["cid"]: r["score"] for r in room["history"][0]["ranking"]} == {
        "cid-g": 1,
        "cid-host": 1,
    }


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
    store[sr.status_key("ABC", 0, 1, "cid-host")] = {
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
    store[sr.status_key("ABC", 0, 1, "cid-host")] = {
        "status": "pending",
        "inflight_since": 1001.0,
        "score": None,
        "raw": None,
        "recognized_rank": None,
    }
    store[sr.status_key("ABC", 0, 1, "cid-g")] = {"status": "guest", "score": None}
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


# ── fetch_bytes : statut et taille contrôlés ───────────────────────────────


def _response(status=200, content=b"", headers=None):
    res = MagicMock()
    res.status_code = status
    res.content = content
    res.headers = headers or {}
    if status >= 400:
        res.raise_for_status.side_effect = RuntimeError(f"HTTP {status}")
    return res


async def test_fetch_bytes_returns_the_body_on_200(mocker):
    req = mocker.patch.object(
        sx, "safe_http_request", return_value=_response(200, b"JPG")
    )
    assert sx.fetch_bytes("https://img/x.jpg") == b"JPG"
    req.assert_called_once_with("GET", "https://img/x.jpg", timeout=15)


async def test_fetch_bytes_raises_on_http_error(mocker):
    """Une page 404 en HTML n'est pas une image : on lève, `_harden` retombe
    sur une manche normale au lieu de tenter PIL sur du HTML."""
    mocker.patch.object(
        sx, "safe_http_request", return_value=_response(404, b"<html>nope</html>")
    )
    with pytest.raises(RuntimeError):
        sx.fetch_bytes("https://img/x.jpg")


async def test_fetch_bytes_refuses_bodies_over_five_megabytes(mocker):
    big = b"x" * (sx.FETCH_MAX_BYTES + 1)
    mocker.patch.object(sx, "safe_http_request", return_value=_response(200, big))
    with pytest.raises(ValueError):
        sx.fetch_bytes("https://img/x.jpg")
    # Content-Length annoncé trop grand : refusé avant même de lire le corps.
    mocker.patch.object(
        sx,
        "safe_http_request",
        return_value=_response(
            200, b"", {"Content-Length": str(sx.FETCH_MAX_BYTES + 1)}
        ),
    )
    with pytest.raises(ValueError):
        sx.fetch_bytes("https://img/x.jpg")
    # Exactement à la borne : accepté.
    ok = b"x" * sx.FETCH_MAX_BYTES
    mocker.patch.object(sx, "safe_http_request", return_value=_response(200, ok))
    assert sx.fetch_bytes("https://img/x.jpg") == ok


# --------------------------------------------------------------------------- #
# claim : lier cid ↔ utilisateur par un jeton Firebase. L'app s'authentifie par
# jeton Bearer et n'ouvre jamais de session Django : scope["user"] est anonyme
# pour tout le monde côté WebSocket, la note IA serait refusée (403) à tous.
# --------------------------------------------------------------------------- #
async def test_claim_binds_user_id_from_a_valid_token(store, clock, mocker):
    store[sr.room_key("ABC")] = _room()
    assert store[sr.room_key("ABC")]["players"]["cid-g"]["user_id"] is None
    verify = mocker.patch.object(sx, "verify_firebase_token", return_value=42)
    g = _consumer(cid="cid-g", channel="chan-g")
    await g.receive(json.dumps({"action": "claim", "token": "tok"}))
    verify.assert_called_once_with("tok")
    assert store[sr.room_key("ABC")]["players"]["cid-g"]["user_id"] == 42


async def test_claim_with_invalid_token_leaves_slot_anonymous(store, clock, mocker):
    store[sr.room_key("ABC")] = _room()
    mocker.patch.object(sx, "verify_firebase_token", return_value=None)
    g = _consumer(cid="cid-g", channel="chan-g")
    await g.receive(json.dumps({"action": "claim", "token": "bad"}))
    assert store[sr.room_key("ABC")]["players"]["cid-g"]["user_id"] is None


async def test_claim_without_token_never_verifies(store, clock, mocker):
    store[sr.room_key("ABC")] = _room()
    verify = mocker.patch.object(sx, "verify_firebase_token")
    await _consumer(cid="cid-g", channel="chan-g").receive(
        json.dumps({"action": "claim"})
    )
    verify.assert_not_called()


def test_verify_firebase_token_returns_the_user_id(mocker):
    verify = mocker.patch.object(
        sx, "authenticate_firebase_token", return_value=MagicMock(id=7)
    )
    assert sx.verify_firebase_token("tok") == 7
    verify.assert_called_once_with("tok")


def test_verify_firebase_token_is_none_when_the_token_is_refused(mocker):
    mocker.patch.object(sx, "authenticate_firebase_token", return_value=None)
    assert sx.verify_firebase_token("tok") is None
