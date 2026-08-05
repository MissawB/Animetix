"""Fixtures de contrat front<->back pour les modes de jeu CPU.

Pourquoi : le bug blindtest du 2026-08-05 (``secret_title: null`` rejeté par le
schéma zod du front, fixé en 7d4273e2) a vécu des semaines alors que pytest ET
vitest passaient — chaque côté validait son bout du fil contre ses propres
mocks. Ces tests matérialisent le contrat en JSON committé, vérifié par les
DEUX suites :

- ici (pytest) : chaque scénario rejoue le flux réel de la vue Django (mêmes
  recettes de mock déterministes que les tests de couverture voisins) et
  compare la réponse à la fixture commitée dans ``tests/contracts/games/``.
  Toute dérive du payload backend fait échouer CE test.
- côté front : ``frontend/src/features/games/services/__tests__/contracts.test.ts``
  rejoue les MÊMES fixtures dans les services (zod/normalisation inclus).
  Tout resserrement du front qui refuserait un payload réel échoue LÀ-BAS.

Ré-enregistrer après un changement de contrat VOULU :

    RECORD_CONTRACTS=1 pytest tests/api/games/test_contract_fixtures.py   # bash
    $env:RECORD_CONTRACTS='1'; pytest tests/api/games/test_contract_fixtures.py  # pwsh

puis relire le diff des JSON comme n'importe quel diff d'API publique, et
relancer la suite vitest de contrat avant de committer les deux ensemble.

Les scénarios n'utilisent QUE des mocks déterministes (aucun timestamp, aucun
aléa) : l'égalité est stricte sur tout le payload. L'aléa du start Quiz-Who
est patché explicitement dans son scénario (sample → N premiers, choice →
premier) ; les scénarios ask/guess partent d'une session semée.
"""

import json
import os
from pathlib import Path
from types import SimpleNamespace
from unittest import mock
from unittest.mock import MagicMock

import pytest
from animetix.containers import container
from dependency_injector import providers
from django.contrib.auth.models import User
from django.urls import reverse

FIXTURE_DIR = Path(__file__).resolve().parents[2] / "contracts" / "games"
RECORD = os.environ.get("RECORD_CONTRACTS") == "1"


@pytest.fixture(autouse=True)
def _wire_quiz_who():
    """Le conftest partagé (`_rewire_game_modules`) ne connaît pas quiz_who."""
    import animetix.api.games.quiz_who as quiz_who_mod

    container.wire(modules=[quiz_who_mod])
    yield


def contract(name: str, resp):
    """Vérifie (ou enregistre, sous RECORD_CONTRACTS=1) la fixture ``name``."""
    assert (
        resp.status_code == 200
    ), f"{name}: HTTP {resp.status_code} — {resp.content!r}"
    payload = resp.json()
    path = FIXTURE_DIR / f"{name}.json"
    if RECORD:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        return payload
    assert path.exists(), (
        f"Fixture de contrat manquante : {path}.\n"
        "Enregistrer avec RECORD_CONTRACTS=1 (voir docstring du module)."
    )
    committed = json.loads(path.read_text(encoding="utf-8"))
    assert payload == committed, (
        f"Le payload de « {name} » a dérivé de la fixture commitée.\n"
        "Si le changement de contrat est VOULU : ré-enregistrer avec "
        "RECORD_CONTRACTS=1, relire le diff JSON, et relancer la suite vitest "
        "de contrat (contracts.test.ts) avant de committer les deux ensemble."
    )
    return payload


# --------------------------------------------------------------------------- #
# Blindtest — le mode du bug fondateur. Scénario clé : guess_wrong, dont le
# secret_title est null (caché tant que la manche tourne).
# --------------------------------------------------------------------------- #

_BT_CATALOG = {
    "title_to_full_data": {
        "Naruto": {"image": "http://naruto.jpg"},
        "Bleach": {"image": "http://bleach.jpg"},
    }
}

_BT_THEME = {
    "anime_title": "Naruto",
    "video_url": "http://video.mp4",
    "type": "OP",
    "sequence": 1,
    "song_title": "Blue Bird",
    "artists": ["Ikimono"],
}


def _bt_state(**kwargs):
    defaults = dict(
        secret=None,
        video=None,
        type=None,
        sequence=None,
        song=None,
        artists=None,
        guesses=[],
        game_over=False,
        is_daily=False,
        difficulty="Normal",
    )
    defaults.update(kwargs)
    return SimpleNamespace(**defaults)


def _bt_overrides(cat_data=_BT_CATALOG, state=None, is_correct=False):
    cat = MagicMock()
    cat.load_data.return_value = cat_data
    bt = MagicMock()
    bt.get_random_theme.return_value = _BT_THEME
    bt.get_state.return_value = state if state is not None else _bt_state()
    game = MagicMock()
    game.check_title_match.return_value = is_correct
    return cat, bt, game


@pytest.mark.django_db
def test_blindtest_start(api_client):
    cat, bt, _ = _bt_overrides()
    with (
        container.core.catalog_service.override(providers.Object(cat)),
        container.core.blind_test_service.override(providers.Object(bt)),
    ):
        resp = api_client.post(
            reverse("api_blindtest_start"), {"type": "OP"}, format="json"
        )
    contract("blindtest_start", resp)


@pytest.mark.django_db
def test_blindtest_state_running(api_client):
    cat, bt, _ = _bt_overrides(
        state=_bt_state(
            secret="Naruto",
            video="http://video.mp4",
            type="OP",
            sequence=1,
            song="Blue Bird",
            artists=["Ikimono"],
            guesses=[
                {"title": "Bleach", "image": "http://bleach.jpg", "is_correct": False}
            ],
        )
    )
    with (
        container.core.catalog_service.override(providers.Object(cat)),
        container.core.blind_test_service.override(providers.Object(bt)),
    ):
        resp = api_client.get(reverse("api_blindtest_state"))
    payload = contract("blindtest_state_running", resp)
    # Garde-fou explicite : le secret est null tant que la manche tourne.
    assert payload["secret_title"] is None


@pytest.mark.django_db
def test_blindtest_guess_wrong(api_client):
    """LE scénario de la régression : un essai faux renvoie secret_title: null."""
    cat, bt, game = _bt_overrides(
        state=_bt_state(
            secret="Naruto",
            type="OP",
            sequence=1,
            song="Blue Bird",
            artists=["Ikimono"],
        ),
        is_correct=False,
    )
    with (
        container.core.catalog_service.override(providers.Object(cat)),
        container.core.blind_test_service.override(providers.Object(bt)),
        container.core.game_service.override(providers.Object(game)),
    ):
        resp = api_client.post(
            reverse("api_blindtest_guess"), {"guess": "Bleach"}, format="json"
        )
    payload = contract("blindtest_guess_wrong", resp)
    assert payload["secret_title"] is None


@pytest.mark.django_db
def test_blindtest_guess_win(api_client):
    cat, bt, game = _bt_overrides(
        state=_bt_state(
            secret="Naruto",
            type="OP",
            sequence=1,
            song="Blue Bird",
            artists=["Ikimono"],
        ),
        is_correct=True,
    )
    with (
        container.core.catalog_service.override(providers.Object(cat)),
        container.core.blind_test_service.override(providers.Object(bt)),
        container.core.game_service.override(providers.Object(game)),
    ):
        resp = api_client.post(
            reverse("api_blindtest_guess"), {"guess": "Naruto"}, format="json"
        )
    contract("blindtest_guess_win", resp)


# --------------------------------------------------------------------------- #
# Classic
# --------------------------------------------------------------------------- #

_CLASSIC_CATALOG = {
    "title_to_full_data": {
        "Naruto": {
            "id": 1,
            "title": "Naruto",
            "description": "Ninja anime " * 30,
            "image": "http://img.jpg",
            "title_english": "Naruto EN",
            "title_native": "Naruto JP",
            "origin": "Japan",
            "year": 2002,
            "tags": ["action", "ninja", "shonen", "adventure", "battle", "extra"],
            "metadata": {"studio": "Pierrot"},
        },
        "Bleach": {
            "id": 3,
            "title": "Bleach",
            "description": "Soul reaper anime",
            "image": "http://img3.jpg",
        },
    },
    "titles": ["Naruto", "Bleach"],
    "title_to_index": {"Naruto": 1, "Bleach": 3},
    "lookup": [{"id": 1, "title": "Naruto"}, {"id": 3, "title": "Bleach"}],
}


def _classic_start(api_client, cat, game):
    """Démarre une partie avec secret fixé (chemin staff, comme la couverture)."""
    return api_client.post(
        reverse("api_classic_start"),
        {"media_type": "Anime", "override_secret": "Naruto"},
        format="json",
    )


def _classic_overrides(is_correct=False):
    cat = MagicMock()
    cat.get_catalog.return_value = _CLASSIC_CATALOG
    game = MagicMock()
    game.check_title_match.return_value = is_correct
    return cat, game


@pytest.fixture
def staff_client(api_client):
    user = User.objects.create_user("contract_staff", password="x", is_staff=True)
    api_client.force_authenticate(user=user)
    profile = getattr(user, "profile", None)
    if profile is not None:
        profile.add_win = MagicMock(return_value=[])
    return api_client


@pytest.mark.django_db
def test_classic_start_and_state(staff_client):
    cat, game = _classic_overrides()
    with (
        container.core.catalog_service.override(providers.Object(cat)),
        container.core.game_service.override(providers.Object(game)),
    ):
        start = _classic_start(staff_client, cat, game)
        contract("classic_start", start)
        state = staff_client.get(reverse("api_classic_state"))
    payload = contract("classic_state_running", state)
    assert payload["secret_title"] is None  # caché en cours de partie


@pytest.mark.django_db
def test_classic_guess_wrong(staff_client):
    cat, game = _classic_overrides(is_correct=False)
    with (
        container.core.catalog_service.override(providers.Object(cat)),
        container.core.game_service.override(providers.Object(game)),
    ):
        _classic_start(staff_client, cat, game)
        resp = staff_client.post(
            reverse("api_classic_guess"), {"guess": "Bleach"}, format="json"
        )
    contract("classic_guess_wrong", resp)


@pytest.mark.django_db
def test_classic_guess_win(staff_client):
    cat, game = _classic_overrides(is_correct=True)
    with (
        container.core.catalog_service.override(providers.Object(cat)),
        container.core.game_service.override(providers.Object(game)),
    ):
        _classic_start(staff_client, cat, game)
        resp = staff_client.post(
            reverse("api_classic_guess"), {"guess": "Naruto"}, format="json"
        )
    contract("classic_guess_win", resp)


# --------------------------------------------------------------------------- #
# Emoji — anonyme (AllowAny) : pas d'achievements, payload déterministe.
# --------------------------------------------------------------------------- #

_EMOJI_CATALOG = {
    "db": [{"id": 1, "title": "Naruto"}, {"id": 2, "title": "Bleach"}],
    "title_to_full_data": {
        "Naruto": {
            "title": "Naruto",
            "title_english": "Naruto EN",
            "title_native": "ナルト",
            "image": "http://img.jpg",
            "description": "Ninja anime",
        },
        "Bleach": {
            "title": "Bleach",
            "title_english": "Bleach EN",
            "title_native": "ブリーチ",
            "image": "http://img2.jpg",
            "description": "Soul reaper",
        },
    },
    "title_to_index": {"Naruto": 1, "Bleach": 2},
    "lookup": [{"title": "Naruto"}, {"title": "Bleach"}],
}


def _emoji_overrides(is_correct=False):
    cat = MagicMock()
    cat.load_data.return_value = _EMOJI_CATALOG
    emoji = MagicMock()
    emoji.select_secret.return_value = "Naruto"
    emoji.build_sequence.return_value = ["🍥", "🦊"]
    game = MagicMock()
    game.check_title_match.return_value = is_correct
    return cat, emoji, game


def _emoji_start(api_client):
    return api_client.post(
        reverse("api_emoji_start"), {"media_type": "Anime"}, format="json"
    )


@pytest.mark.django_db
def test_emoji_start(api_client):
    cat, emoji, _ = _emoji_overrides()
    with (
        container.core.catalog_service.override(providers.Object(cat)),
        container.core.emoji_service.override(providers.Object(emoji)),
    ):
        resp = _emoji_start(api_client)
    contract("emoji_start", resp)


@pytest.mark.django_db
def test_emoji_guess_wrong(api_client):
    cat, emoji, game = _emoji_overrides(is_correct=False)
    with (
        container.core.catalog_service.override(providers.Object(cat)),
        container.core.emoji_service.override(providers.Object(emoji)),
        container.core.game_service.override(providers.Object(game)),
    ):
        _emoji_start(api_client)
        resp = api_client.post(
            reverse("api_emoji_guess"), {"guess": "Bleach"}, format="json"
        )
    contract("emoji_guess_wrong", resp)


@pytest.mark.django_db
def test_emoji_guess_win(api_client):
    cat, emoji, game = _emoji_overrides(is_correct=True)
    with (
        container.core.catalog_service.override(providers.Object(cat)),
        container.core.emoji_service.override(providers.Object(emoji)),
        container.core.game_service.override(providers.Object(game)),
    ):
        _emoji_start(api_client)
        resp = api_client.post(
            reverse("api_emoji_guess"), {"guess": "Naruto"}, format="json"
        )
    contract("emoji_guess_win", resp)


# --------------------------------------------------------------------------- #
# Covertest — l'état vit dans la session (voir test_covertest_coverage).
# --------------------------------------------------------------------------- #

_COVER_CATALOG = {
    "title_to_full_data": {
        "Berserk": {"image": "b.jpg"},
        "Vinland": {"image": "v.jpg"},
    }
}

_COVER = {
    "manga_title": "Berserk",
    "cover_url": "http://cover.jpg",
    "locale": "ja",
    "volume": 1,
}


def _cover_seed_session(api_client, secret="Berserk", guesses=None, game_over=False):
    session = api_client.session
    session.update(
        {
            "covertest_secret": secret,
            "covertest_url": "http://cover.jpg",
            "covertest_locale": "ja",
            "covertest_volume": 1,
            "covertest_guesses": guesses if guesses is not None else [],
            "covertest_game_over": game_over,
            "covertest_is_daily": False,
        }
    )
    session.save()


def _cover_state(**kwargs):
    defaults = dict(
        secret=None,
        url=None,
        locale=None,
        volume=None,
        guesses=[],
        game_over=False,
        is_daily=False,
    )
    defaults.update(kwargs)
    return SimpleNamespace(**defaults)


def _cover_overrides(state=None, is_correct=False):
    cat = MagicMock()
    cat.load_data.return_value = _COVER_CATALOG
    cover = MagicMock()
    cover.get_state.return_value = state if state is not None else _cover_state()
    cover.get_random_cover.return_value = _COVER
    game = MagicMock()
    game.check_title_match.return_value = is_correct
    return cat, cover, game


@pytest.mark.django_db
def test_covertest_state_autostart(api_client):
    cat, cover, _ = _cover_overrides()
    with (
        container.core.catalog_service.override(providers.Object(cat)),
        container.core.cover_test_service.override(providers.Object(cover)),
    ):
        resp = api_client.get(reverse("api_covertest_state"))
    payload = contract("covertest_state_autostart", resp)
    assert payload["secret_title"] is None


@pytest.mark.django_db
def test_covertest_guess_wrong(api_client):
    cat, cover, game = _cover_overrides(
        state=_cover_state(secret="Berserk"), is_correct=False
    )
    _cover_seed_session(api_client, secret="Berserk")
    with (
        container.core.catalog_service.override(providers.Object(cat)),
        container.core.cover_test_service.override(providers.Object(cover)),
        container.core.game_service.override(providers.Object(game)),
    ):
        resp = api_client.post(
            reverse("api_covertest_guess"), {"guess": "Vinland"}, format="json"
        )
    contract("covertest_guess_wrong", resp)


@pytest.mark.django_db
def test_covertest_guess_win(api_client):
    cat, cover, game = _cover_overrides(
        state=_cover_state(secret="Berserk"), is_correct=True
    )
    _cover_seed_session(api_client, secret="Berserk")
    with (
        container.core.catalog_service.override(providers.Object(cat)),
        container.core.cover_test_service.override(providers.Object(cover)),
        container.core.game_service.override(providers.Object(game)),
    ):
        resp = api_client.post(
            reverse("api_covertest_guess"), {"guess": "Berserk"}, format="json"
        )
    contract("covertest_guess_win", resp)


# --------------------------------------------------------------------------- #
# Vision — guess authentifié (quota + guardrail mockés) ; add_win -> [].
# --------------------------------------------------------------------------- #

_VISION_SECRET = {"id": 7, "title": "Naruto", "image": "http://img.jpg"}


def _vision_state(**kwargs):
    defaults = dict(
        secret_id=None,
        secret_title=None,
        image_url=None,
        media_type="Anime",
        is_daily=False,
        game_over=False,
        guesses=[],
        best_score=0,
    )
    defaults.update(kwargs)
    return SimpleNamespace(**defaults)


def _vision_guess_overrides(score, state):
    vision = MagicMock()
    vision.get_state.return_value = state
    vision.calculate_score.return_value = score
    guard = MagicMock()
    guard.validate_input.return_value = {"is_safe": True}
    usage = MagicMock()
    usage.check_quota.return_value = True
    return vision, guard, usage


def _vision_auth(api_client, name):
    user = User.objects.create_user(name, password="x")
    api_client.force_authenticate(user=user)
    profile = getattr(user, "profile", None)
    if profile is not None:
        profile.add_win = MagicMock(return_value=[])
    return user


@pytest.mark.django_db
def test_vision_start(api_client):
    cat = MagicMock()
    cat.load_data.return_value = {"title_to_full_data": {}}
    vision = MagicMock()
    vision.select_secret.return_value = _VISION_SECRET
    vision.get_state.return_value = _vision_state()
    with (
        container.core.catalog_service.override(providers.Object(cat)),
        container.core.vision_service.override(providers.Object(vision)),
    ):
        resp = api_client.post(
            reverse("api_vision_start"), {"media_type": "Anime"}, format="json"
        )
    contract("vision_start", resp)


@pytest.mark.django_db
def test_vision_guess_scored(api_client):
    _vision_auth(api_client, "contract_vision_wrong")
    vision, guard, usage = _vision_guess_overrides(
        score=40,
        state=_vision_state(secret_id="7", secret_title="Naruto", best_score=80),
    )
    with (
        container.core.vision_service.override(providers.Object(vision)),
        container.core.guardrail_service.override(providers.Object(guard)),
        container.infrastructure.usage_port.override(providers.Object(usage)),
    ):
        resp = api_client.post(
            reverse("api_vision_guess"), {"description": "a ninja"}, format="json"
        )
    payload = contract("vision_guess_scored", resp)
    assert payload["is_correct"] is False


@pytest.mark.django_db
def test_vision_guess_win(api_client):
    _vision_auth(api_client, "contract_vision_win")
    vision, guard, usage = _vision_guess_overrides(
        score=95,
        state=_vision_state(secret_id="7", secret_title="Naruto", best_score=0),
    )
    with (
        container.core.vision_service.override(providers.Object(vision)),
        container.core.guardrail_service.override(providers.Object(guard)),
        container.infrastructure.usage_port.override(providers.Object(usage)),
    ):
        resp = api_client.post(
            reverse("api_vision_guess"), {"description": "a ninja"}, format="json"
        )
    contract("vision_guess_win", resp)


# --------------------------------------------------------------------------- #
# Quiz-Who — session semée (le start tire le board au hasard : non couvert).
# Fake engine déterministe identique à test_quiz_who_coverage.
# --------------------------------------------------------------------------- #


class _Formatter:
    def format(self, at):
        return f"est {at}"


class _FakeEngine:
    formatter = _Formatter()

    def _item_attribute_set(self, item, fine):
        # Liste ordonnée, PAS un set : la vue start itère dessus pour compter
        # les attributs, et l'ordre d'insertion du compteur détermine l'ordre
        # des `questions` du payload. Un set de str varie avec PYTHONHASHSEED
        # d'un process à l'autre — la fixture ne serait pas déterministe.
        return list(item.get("attrs", []))

    def _check_attribute_instance(self, item, attr, fine):
        return attr in item.get("attrs", [])


def _qw_db(n=16):
    db = []
    for i in range(n):
        attrs = ["commun"]
        if i < n // 2:
            attrs.append("fille")
        if i % 2 == 0:
            attrs.append("magie")
        db.append(
            {"id": str(i), "title": f"C{i}", "image": f"i{i}.png", "attrs": attrs}
        )
    return db


def _qw_overrides():
    db = _qw_db()
    cat = MagicMock()
    cat.load_data.return_value = {
        "db": db,
        "id_to_full_data": {it["id"]: it for it in db},
    }
    cat.get_akinetix_attributes.return_value = {}
    ak = MagicMock()
    ak.engine = _FakeEngine()
    return cat, ak


def _qw_seed(api_client, secret="0", asked=None):
    session = api_client.session
    session.update(
        {
            "quizwho_secret": secret,
            "quizwho_board": [str(i) for i in range(16)],
            "quizwho_eliminated": [],
            "quizwho_asked": asked if asked is not None else [],
            "quizwho_over": False,
            "quizwho_media_type": "Anime",
        }
    )
    session.save()


@pytest.mark.django_db
def test_quizwho_start(api_client):
    """Start rendu déterministe en patchant l'aléa de la vue : ``random.sample``
    prend les N premiers du pool, ``random.choice`` le premier du board. Le tri
    des questions est déjà stable (sort stable sur un dict d'insertion)."""
    import animetix.api.games.quiz_who as quiz_who_mod

    cat, ak = _qw_overrides()
    with (
        container.core.catalog_service.override(providers.Object(cat)),
        container.core.akinetix_service.override(providers.Object(ak)),
        mock.patch.object(
            quiz_who_mod.random, "sample", side_effect=lambda pop, k: list(pop[:k])
        ),
        mock.patch.object(
            quiz_who_mod.random, "choice", side_effect=lambda seq: seq[0]
        ),
    ):
        resp = api_client.post(
            reverse("api_quiz_who_start"), {"media_type": "Anime"}, format="json"
        )
    payload = contract("quizwho_start", resp)
    assert payload["game_over"] is False
    assert len(payload["board"]) == 16


@pytest.mark.django_db
def test_quizwho_ask(api_client):
    _qw_seed(api_client, secret="0")
    cat, ak = _qw_overrides()
    with (
        container.core.catalog_service.override(providers.Object(cat)),
        container.core.akinetix_service.override(providers.Object(ak)),
    ):
        resp = api_client.post(
            reverse("api_quiz_who_ask"), {"attribute": "fille"}, format="json"
        )
    contract("quizwho_ask", resp)


@pytest.mark.django_db
def test_quizwho_guess_wrong(api_client):
    _qw_seed(api_client, secret="3")
    cat, ak = _qw_overrides()
    with (
        container.core.catalog_service.override(providers.Object(cat)),
        container.core.akinetix_service.override(providers.Object(ak)),
    ):
        resp = api_client.post(
            reverse("api_quiz_who_guess"), {"guess_id": "5"}, format="json"
        )
    contract("quizwho_guess_wrong", resp)


@pytest.mark.django_db
def test_quizwho_guess_win(api_client):
    _qw_seed(api_client, secret="3", asked=["fille"])
    cat, ak = _qw_overrides()
    with (
        container.core.catalog_service.override(providers.Object(cat)),
        container.core.akinetix_service.override(providers.Object(ak)),
    ):
        resp = api_client.post(
            reverse("api_quiz_who_guess"), {"guess_id": "3"}, format="json"
        )
    contract("quizwho_guess_win", resp)
