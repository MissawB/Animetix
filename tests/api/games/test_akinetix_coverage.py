"""Coverage tests for animetix.api.games.akinetix.

Exercises the Akinetix endpoints (state / start / answer / confirm) against the
real Django session. The DI ``catalog_service`` / ``akinetix_service`` providers
are mocked via instance-level container overrides.

``akinetix_service`` is a mock; ``get_state`` / ``start_new_game`` /
``process_answer`` return controllable ``SimpleNamespace`` objects standing in
for the Akinetix state.
"""

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from animetix.containers import container
from dependency_injector import providers
from django.contrib.auth.models import User
from django.urls import reverse


def _state(**kwargs):
    defaults = dict(
        current_q=None,
        history=[],
        game_over=False,
        ai_guess=None,
        is_daily=False,
        confidence=0.0,
        asked_attrs=[],
        rejected_guesses=[],
    )
    defaults.update(kwargs)
    return SimpleNamespace(**defaults)


_CAT = {"db": [{"name": "Goku"}, {"name": "Luffy"}]}


# --------------------------------------------------------------------------- #
# AkinetixGameStateView
# --------------------------------------------------------------------------- #
@pytest.mark.django_db
def test_state_no_game(api_client):
    ak = MagicMock()
    ak.get_state.return_value = _state(current_q=None)
    with container.core.akinetix_service.override(providers.Object(ak)):
        resp = api_client.get(reverse("api_akinetix_state"))
    assert resp.status_code == 400
    assert resp.json()["error"] == "No game in progress"


@pytest.mark.django_db
def test_state_in_progress_with_model_dump_history(api_client):
    """history holding a model_dump-capable object exercises that branch."""
    q = MagicMock()
    q.model_dump.return_value = {"q": "Is it a hero?", "a": "OUI"}
    ak = MagicMock()
    ak.get_state.return_value = _state(
        current_q="Is it a villain?", history=[q], ai_guess=None
    )
    with container.core.akinetix_service.override(providers.Object(ak)):
        resp = api_client.get(reverse("api_akinetix_state"))
    assert resp.status_code == 200
    data = resp.json()
    assert data["current_question"] == "Is it a villain?"
    assert data["history"][0] == {"q": "Is it a hero?", "a": "OUI"}
    assert data["game_over"] is False


# --------------------------------------------------------------------------- #
# AkinetixGameStartView
# --------------------------------------------------------------------------- #
@pytest.mark.django_db
def test_start_invalid_serializer(api_client):
    ak = MagicMock()
    cat = MagicMock()
    with (
        container.core.catalog_service.override(providers.Object(cat)),
        container.core.akinetix_service.override(providers.Object(ak)),
    ):
        resp = api_client.post(
            reverse("api_akinetix_start"),
            {"media_type": "NotAType"},
            format="json",
        )
    assert resp.status_code == 400
    assert "media_type" in resp.json()


@pytest.mark.django_db
def test_start_catalog_not_found(api_client):
    cat = MagicMock()
    cat.load_data.return_value = None
    ak = MagicMock()
    with (
        container.core.catalog_service.override(providers.Object(cat)),
        container.core.akinetix_service.override(providers.Object(ak)),
    ):
        resp = api_client.post(
            reverse("api_akinetix_start"), {"media_type": "Anime"}, format="json"
        )
    assert resp.status_code == 404
    assert resp.json()["error"] == "Catalog not found"


@pytest.mark.django_db
def test_start_success(api_client):
    cat = MagicMock()
    cat.load_data.return_value = _CAT
    ak = MagicMock()
    ak.start_new_game.return_value = _state(current_q="First question?", history=[])
    with (
        container.core.catalog_service.override(providers.Object(cat)),
        container.core.akinetix_service.override(providers.Object(ak)),
    ):
        resp = api_client.post(
            reverse("api_akinetix_start"), {"media_type": "Anime"}, format="json"
        )
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "started"
    assert data["current_question"] == "First question?"
    ak.save_state.assert_called_once()


@pytest.mark.django_db
def test_start_daily_sets_flag(api_client):
    cat = MagicMock()
    cat.load_data.return_value = _CAT
    ak = MagicMock()
    ak.start_new_game.return_value = _state(current_q="Q?", history=[], is_daily=False)
    with (
        container.core.catalog_service.override(providers.Object(cat)),
        container.core.akinetix_service.override(providers.Object(ak)),
    ):
        resp = api_client.post(
            reverse("api_akinetix_start"),
            {"media_type": "Anime", "is_daily": True},
            format="json",
        )
    assert resp.status_code == 200
    assert resp.json()["is_daily"] is True


# --------------------------------------------------------------------------- #
# AkinetixGameAnswerView
# --------------------------------------------------------------------------- #
@pytest.mark.django_db
def test_answer_no_game(api_client):
    cat = MagicMock()
    ak = MagicMock()
    ak.get_state.return_value = _state(current_q=None)
    with (
        container.core.catalog_service.override(providers.Object(cat)),
        container.core.akinetix_service.override(providers.Object(ak)),
    ):
        resp = api_client.post(
            reverse("api_akinetix_answer"), {"answer": "OUI"}, format="json"
        )
    assert resp.status_code == 400
    assert resp.json()["error"] == "No game in progress"


@pytest.mark.django_db
def test_answer_game_over(api_client):
    cat = MagicMock()
    ak = MagicMock()
    ak.get_state.return_value = _state(current_q="Q?", game_over=True)
    with (
        container.core.catalog_service.override(providers.Object(cat)),
        container.core.akinetix_service.override(providers.Object(ak)),
    ):
        resp = api_client.post(
            reverse("api_akinetix_answer"), {"answer": "OUI"}, format="json"
        )
    assert resp.status_code == 400
    assert resp.json()["error"] == "Game already over"


@pytest.mark.django_db
def test_answer_invalid_serializer(api_client):
    cat = MagicMock()
    ak = MagicMock()
    ak.get_state.return_value = _state(current_q="Q?")
    with (
        container.core.catalog_service.override(providers.Object(cat)),
        container.core.akinetix_service.override(providers.Object(ak)),
    ):
        resp = api_client.post(
            reverse("api_akinetix_answer"), {"answer": "MAYBE"}, format="json"
        )
    assert resp.status_code == 400
    assert "answer" in resp.json()


@pytest.mark.django_db
def test_answer_catalog_not_found(api_client):
    cat = MagicMock()
    cat.load_data.return_value = None
    ak = MagicMock()
    ak.get_state.return_value = _state(current_q="Q?")
    with (
        container.core.catalog_service.override(providers.Object(cat)),
        container.core.akinetix_service.override(providers.Object(ak)),
    ):
        resp = api_client.post(
            reverse("api_akinetix_answer"), {"answer": "OUI"}, format="json"
        )
    assert resp.status_code == 404
    assert resp.json()["error"] == "Catalog not found"


@pytest.mark.django_db
def test_answer_success(api_client):
    cat = MagicMock()
    cat.load_data.return_value = _CAT
    ak = MagicMock()
    ak.get_state.return_value = _state(current_q="Q?")
    ak.process_answer.return_value = _state(
        current_q="Next?", history=[{"q": "Q?", "a": "OUI"}], game_over=False
    )
    with (
        container.core.catalog_service.override(providers.Object(cat)),
        container.core.akinetix_service.override(providers.Object(ak)),
    ):
        resp = api_client.post(
            reverse("api_akinetix_answer"), {"answer": "OUI"}, format="json"
        )
    assert resp.status_code == 200
    data = resp.json()
    assert data["current_question"] == "Next?"
    assert data["history"][0] == {"q": "Q?", "a": "OUI"}
    ak.save_state.assert_called_once()


@pytest.mark.django_db
def test_answer_reapplies_difficulty_slice(api_client):
    """Régression prod (IndexError index 500) : le start borne le catalogue par
    difficulté mais la vue answer passait le catalogue complet au moteur.
    La même tranche doit être re-appliquée à chaque réponse."""
    big_cat = {"db": [{"name": f"c{i}"} for i in range(200)]}
    cat = MagicMock()
    cat.load_data.return_value = big_cat
    ak = MagicMock()
    ak.start_new_game.return_value = _state(current_q="Q?", history=[])
    ak.get_state.return_value = _state(current_q="Q?")
    ak.process_answer.return_value = _state(current_q="Next?", history=[])
    with (
        container.core.catalog_service.override(providers.Object(cat)),
        container.core.akinetix_service.override(providers.Object(ak)),
    ):
        resp = api_client.post(
            reverse("api_akinetix_start"),
            {"media_type": "Anime", "difficulty": "Easy"},
            format="json",
        )
        assert resp.status_code == 200
        # Easy = top 150 : le start borne déjà le pool.
        assert len(ak.start_new_game.call_args[0][0]) == 150

        resp = api_client.post(
            reverse("api_akinetix_answer"), {"answer": "OUI"}, format="json"
        )
    assert resp.status_code == 200
    assert len(ak.process_answer.call_args[0][0]) == 150


# --------------------------------------------------------------------------- #
# AkinetixGameConfirmView
# --------------------------------------------------------------------------- #
@pytest.mark.django_db
def test_confirm_no_game(api_client):
    ak = MagicMock()
    ak.get_state.return_value = _state(current_q=None, ai_guess=None)
    with container.core.akinetix_service.override(providers.Object(ak)):
        resp = api_client.post(
            reverse("api_akinetix_confirm"), {"correct": True}, format="json"
        )
    assert resp.status_code == 400
    assert resp.json()["error"] == "No game in progress to confirm"


@pytest.mark.django_db
def test_confirm_invalid_serializer(api_client):
    ak = MagicMock()
    ak.get_state.return_value = _state(current_q="Q?", ai_guess="Goku")
    with container.core.akinetix_service.override(providers.Object(ak)):
        resp = api_client.post(reverse("api_akinetix_confirm"), {}, format="json")
    assert resp.status_code == 400
    assert "correct" in resp.json()


@pytest.mark.django_db
def test_confirm_correct_ai_won(api_client):
    """correct=True -> AI guessed right, GameplaySession was_won=True."""
    from animetix.models import GameplaySession

    ak = MagicMock()
    ak.get_state.return_value = _state(
        current_q="Q?", ai_guess="Goku", history=[{"q": "Q?", "a": "OUI"}]
    )
    with container.core.akinetix_service.override(providers.Object(ak)):
        resp = api_client.post(
            reverse("api_akinetix_confirm"), {"correct": True}, format="json"
        )
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "confirmed"
    assert data["was_won"] is True
    assert data["user_won"] is False
    ak.reset_state.assert_called_once()
    assert GameplaySession.objects.filter(target_item="Goku", was_won=True).exists()


@pytest.mark.django_db
def test_confirm_incorrect_missing_actual_target(api_client):
    ak = MagicMock()
    ak.get_state.return_value = _state(current_q="Q?", ai_guess="Goku")
    with container.core.akinetix_service.override(providers.Object(ak)):
        resp = api_client.post(
            reverse("api_akinetix_confirm"),
            {"correct": False},
            format="json",
        )
    assert resp.status_code == 400
    assert "must specify the character" in resp.json()["error"]


@pytest.mark.django_db
def test_confirm_incorrect_cheat_detected(api_client):
    """actual_target equals the AI guess -> cheat detected -> 403."""
    ak = MagicMock()
    ak.get_state.return_value = _state(current_q="Q?", ai_guess="Goku")
    with container.core.akinetix_service.override(providers.Object(ak)):
        resp = api_client.post(
            reverse("api_akinetix_confirm"),
            {"correct": False, "actual_target": "goku"},
            format="json",
        )
    assert resp.status_code == 403
    data = resp.json()
    assert data["is_cheat"] is True


@pytest.mark.django_db
def test_confirm_incorrect_user_won_authenticated(api_client):
    """correct=False with a distinct actual_target -> user won, XP awarded."""
    from animetix.models import GameplaySession

    user = User.objects.create_user("akwin", password="x")
    api_client.force_authenticate(user=user)
    ach = MagicMock()
    ach.name = "Ak Win"
    ach.description = "d"
    ach.xp_reward = 5
    ach.badge_url = "http://b.png"
    user.profile.add_win = MagicMock(return_value=[ach])

    ak = MagicMock()
    ak.get_state.return_value = _state(
        current_q="Q?", ai_guess="Goku", history=[{"q": "Q?", "a": "NON"}]
    )
    with container.core.akinetix_service.override(providers.Object(ak)):
        resp = api_client.post(
            reverse("api_akinetix_confirm"),
            {"correct": False, "actual_target": "Luffy"},
            format="json",
        )
    assert resp.status_code == 200
    data = resp.json()
    assert data["was_won"] is False
    assert data["user_won"] is True
    assert data["newly_unlocked_achievements"][0]["name"] == "Ak Win"
    ak.reset_state.assert_called_once()
    assert GameplaySession.objects.filter(target_item="Luffy", was_won=False).exists()


@pytest.mark.django_db
def test_confirm_incorrect_add_win_raises_is_handled(api_client):
    user = User.objects.create_user("akwinerr", password="x")
    api_client.force_authenticate(user=user)
    user.profile.add_win = MagicMock(side_effect=RuntimeError("boom"))

    ak = MagicMock()
    ak.get_state.return_value = _state(current_q="Q?", ai_guess="Goku", history=[])
    with container.core.akinetix_service.override(providers.Object(ak)):
        resp = api_client.post(
            reverse("api_akinetix_confirm"),
            {"correct": False, "actual_target": "Luffy"},
            format="json",
        )
    assert resp.status_code == 200
    assert resp.json()["newly_unlocked_achievements"] == []


# --------------------------------------------------------------------------- #
# Une devinette fausse relance la partie (mesure du 2026-08-09 : 8 a 10 % des
# parties se terminaient sur un nom faux avec vingt tours de budget restant).
# --------------------------------------------------------------------------- #
@pytest.mark.django_db
def test_confirm_incorrect_resumes_instead_of_ending(api_client):
    ak = MagicMock()
    ak.engine.MAX_GUESSES = 3
    ak.get_state.return_value = _state(current_q="Q?", ai_guess="Goku")
    ak.reject_guess.return_value = _state(
        current_q="Une autre question ?",
        ai_guess=None,
        game_over=False,
        confidence=0.4,
        rejected_guesses=["Goku"],
    )
    cat = MagicMock()
    cat.load_data.return_value = _CAT
    with container.core.akinetix_service.override(providers.Object(ak)):
        with container.core.catalog_service.override(providers.Object(cat)):
            resp = api_client.post(
                reverse("api_akinetix_confirm"),
                {"correct": False},
                format="json",
            )
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "resumed"
    assert data["game_over"] is False
    assert data["current_question"] == "Une autre question ?"
    assert data["rejected_guesses"] == ["Goku"]
    assert data["guesses_left"] == 2
    # Le joueur n'a PAS eu a nommer sa cible : la partie continue.
    ak.save_state.assert_called_once()


@pytest.mark.django_db
def test_confirm_incorrect_without_target_still_400_once_exhausted(api_client):
    """Quand le moteur ne peut plus relancer, l'ancien contrat reprend."""
    ak = MagicMock()
    ak.engine.MAX_GUESSES = 3
    ak.get_state.return_value = _state(current_q="Q?", ai_guess="Goku")
    ak.reject_guess.return_value = _state(ai_guess="Goku", game_over=True)
    cat = MagicMock()
    cat.load_data.return_value = _CAT
    with container.core.akinetix_service.override(providers.Object(ak)):
        with container.core.catalog_service.override(providers.Object(cat)):
            resp = api_client.post(
                reverse("api_akinetix_confirm"),
                {"correct": False},
                format="json",
            )
    assert resp.status_code == 400
    assert "must specify the character" in resp.json()["error"]


@pytest.mark.django_db
def test_give_up_skips_the_relaunch(api_client):
    """`give_up` est la sortie explicite : on ne relance pas malgre le budget."""
    ak = MagicMock()
    ak.engine.MAX_GUESSES = 3
    ak.get_state.return_value = _state(current_q="Q?", ai_guess="Goku")
    cat = MagicMock()
    cat.load_data.return_value = _CAT
    with container.core.akinetix_service.override(providers.Object(ak)):
        with container.core.catalog_service.override(providers.Object(cat)):
            resp = api_client.post(
                reverse("api_akinetix_confirm"),
                {"correct": False, "give_up": True, "actual_target": "Luffy"},
                format="json",
            )
    assert resp.status_code == 200
    assert resp.json()["user_won"] is True
    ak.reject_guess.assert_not_called()


# --------------------------------------------------------------------------- #
# Telemetrie : `was_won` seul ne dit pas COMMENT la partie s'est terminee.
# --------------------------------------------------------------------------- #
@pytest.mark.django_db
def test_confirm_records_the_outcome_and_the_asked_attributes(api_client):
    from animetix.models import GameplaySession

    ak = MagicMock()
    ak.engine.MAX_GUESSES = 3
    ak.get_state.return_value = _state(
        current_q="Q?",
        ai_guess="Goku",
        asked_attrs=[f"genre:G{i}" for i in range(25)],
        rejected_guesses=["Luffy"],
        confidence=0.91,
        history=[
            SimpleNamespace(
                model_dump=lambda: {"q": "Q?", "a": "OUI", "attr": "genre:G0"}
            )
        ],
    )
    with container.core.akinetix_service.override(providers.Object(ak)):
        resp = api_client.post(
            reverse("api_akinetix_confirm"),
            {"correct": True},
            format="json",
        )
    assert resp.status_code == 200
    session = GameplaySession.objects.filter(game_mode="akinetix").latest("created_at")
    assert session.details["outcome"] == "ai_won"
    assert session.details["questions_asked"] == 25
    assert session.details["rejected_guesses"] == ["Luffy"]
    assert session.details["confidence"] == 0.91
    # L'espace de noms de la question est ce qui permettra de mesurer un jour
    # les taux d'ignorance, aujourd'hui simules sur une grille declaree.
    assert session.history[0]["attr"] == "genre:G0"


@pytest.mark.django_db
def test_confirm_distinguishes_a_wrong_guess_from_a_spent_budget(api_client):
    """Deux defaites, deux correctifs differents : elles ne doivent pas se
    confondre dans la meme ligne `was_won=False`."""
    from animetix.models import GameplaySession

    cat = MagicMock()
    cat.load_data.return_value = _CAT
    cases = {
        "turns_spent": dict(
            asked_attrs=[f"a{i}" for i in range(25)], rejected_guesses=[]
        ),
        "guesses_spent": dict(asked_attrs=["a0"], rejected_guesses=["A", "B", "C"]),
    }
    for expected, state_kwargs in cases.items():
        ak = MagicMock()
        ak.engine.MAX_GUESSES = 3
        ak.get_state.return_value = _state(
            current_q="Q?", ai_guess="Goku", confidence=0.5, **state_kwargs
        )
        ak.reject_guess.return_value = _state(ai_guess="Goku", game_over=True)
        with container.core.akinetix_service.override(providers.Object(ak)):
            with container.core.catalog_service.override(providers.Object(cat)):
                resp = api_client.post(
                    reverse("api_akinetix_confirm"),
                    {"correct": False, "actual_target": "Luffy"},
                    format="json",
                )
        assert resp.status_code == 200, expected
        session = GameplaySession.objects.filter(game_mode="akinetix").latest(
            "created_at"
        )
        assert session.details["outcome"] == expected


# --------------------------------------------------------------------------- #
# Vivier de candidats : Game n'a que 37 attributs distincts, donc un plafond
# de reussite de 47,6 % a 500 oeuvres, mesure independamment de l'algorithme.
# --------------------------------------------------------------------------- #
def test_the_shared_rank_is_untouched_for_the_five_other_games():
    """Six jeux partagent AKINETIX_DIFFICULTY_RANK : la derogation ne doit pas
    deborder sur eux."""
    from animetix.services import AKINETIX_DIFFICULTY_RANK, akinetix_pool_limit

    for media_type in ("Anime", "Manga", "Movie", "Character"):
        for difficulty, expected in AKINETIX_DIFFICULTY_RANK.items():
            assert akinetix_pool_limit(media_type, difficulty) == expected


def test_game_gets_a_pool_it_can_actually_discriminate():
    from animetix.services import akinetix_pool_limit

    limits = [
        akinetix_pool_limit("Game", d) for d in ("Easy", "Normal", "Hard", "Impossible")
    ]
    assert limits == [60, 150, 300, 500]
    # Le curseur doit VRAIMENT changer quelque chose : avant, le catalogue Game
    # ne comptant que 500 entrees, trois difficultes sur quatre servaient le
    # meme pool.
    assert len(set(limits)) == 4


def test_an_unknown_difficulty_falls_through_as_before():
    from animetix.services import akinetix_pool_limit

    assert akinetix_pool_limit("Anime", "Nightmare") is None
    assert akinetix_pool_limit("Game", "Nightmare") is None
