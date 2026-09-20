from unittest.mock import MagicMock

import pytest
from core.domain.entities.akinetix import AkinetixGameState
from core.domain.services.akinetix_engine import AkinetixEngine
from core.domain.services.catalog_service import CatalogService


@pytest.fixture
def sample_db():
    return [
        {"id": "1", "title": "Naruto", "genres": ["Action"], "micro_tags": ["ninja"]},
        {
            "id": "2",
            "title": "One Piece",
            "genres": ["Adventure"],
            "micro_tags": ["pirate"],
        },
    ]


@pytest.fixture
def mock_catalog_service():
    service = MagicMock(spec=CatalogService)
    service.get_akinetix_attributes.return_value = {}
    return service


@pytest.fixture
def engine(mock_catalog_service):
    return AkinetixEngine(mock_catalog_service)


def test_start_classical_game(engine, sample_db):
    state = engine.start_game(sample_db, mode="classical")
    assert isinstance(state, AkinetixGameState)
    assert state.game_over is False
    assert state.current_attr is not None
    assert len(state.probs) == 2


def test_process_classical_answer(engine, sample_db):
    state = engine.start_game(sample_db, mode="classical")
    # Forcer un attribut connu pour le test
    state.current_attr = "genre:Action"
    state.current_q = "Est-ce une œuvre Action ?"

    new_state = engine.process_answer(sample_db, state, "OUI", mode="classical")
    assert len(new_state.history) == 1
    assert (
        new_state.probs[0] > new_state.probs[1]
    )  # Naruto (Action) should be more probable


def test_process_classical_answer_survives_catalog_growth(engine, sample_db):
    """Régression prod : l'état est démarré sur un catalogue réduit (tranche de
    difficulté) mais la réponse arrive avec le catalogue complet. Le moteur ne
    doit pas lever IndexError ; il repart d'une distribution uniforme."""
    state = engine.start_game(sample_db[:1], mode="classical")
    state.current_attr = "genre:Action"
    state.current_q = "Est-ce une œuvre Action ?"

    new_state = engine.process_answer(sample_db, state, "OUI", mode="classical")
    assert len(new_state.probs) == len(sample_db)
    assert abs(sum(new_state.probs) - 1.0) < 1e-9


def test_start_rl_game(engine, sample_db):
    state = engine.start_game(sample_db, mode="rl")
    assert isinstance(state, AkinetixGameState)
    assert state.game_over is False
    assert state.current_attr is not None


def test_process_rl_answer(engine, sample_db):
    state = engine.start_game(sample_db, mode="rl")
    new_state = engine.process_answer(sample_db, state, "OUI", mode="rl")
    assert len(new_state.history) == 1
    assert new_state.current_q is not None


_BAD_TAG = "aucune unité de calcul d'IA n'est disponible (Ollama/HF)."


def test_is_valid_micro_tag():
    from core.domain.services.akinetix.question_formatter import is_valid_micro_tag

    assert is_valid_micro_tag("ninja")
    assert is_valid_micro_tag("Esthétique Cyberpunk")
    assert not is_valid_micro_tag(_BAD_TAG)
    assert not is_valid_micro_tag("x" * 60)
    assert not is_valid_micro_tag("")
    assert not is_valid_micro_tag(None)


def test_prepare_classical_data_drops_polluted_micro_tags(engine):
    db = [
        {
            "id": "1",
            "title": "X",
            "genres": ["Action"],
            "micro_tags": ["ninja", _BAD_TAG],
        },
    ]
    _items, attrs = engine._prepare_classical_data(db, {})
    # Le tag entre sous son étiquette canonique du lexique : le catalogue écrit
    # « ninja » (TMDB) et « Ninja » (AniList) pour une seule et même question.
    assert "tag:Ninja" in attrs
    assert all(
        "aucune unité" not in a.lower() and "ollama" not in a.lower() for a in attrs
    )


def test_engine_has_no_cfr_dependency():
    """Le tiebreak CFR (utilités = hash de longueur) est retiré de la sélection."""
    import inspect

    from core.domain.services import akinetix_engine as engine_module

    assert not hasattr(AkinetixEngine, "get_next_question")
    assert "cfr" not in inspect.getsource(engine_module).lower()


def test_selection_prefers_balanced_split(mock_catalog_service):
    """4 items : 'genre:Action' splitte 2/2, 'genre:Western' 1/3 -> EIG choisit 2/2.

    Les étiquettes sont de vrais genres du lexique et non des noms inventés :
    depuis que le pool n'accepte que ce qui se dit en français, un « genre:Moitie »
    ne se dérive plus du tout et le test ne mesurerait plus la sélection.
    """
    import random

    db = [
        {"id": "1", "title": "A", "genres": ["Action", "Western"], "micro_tags": []},
        {"id": "2", "title": "B", "genres": ["Action"], "micro_tags": []},
        {"id": "3", "title": "C", "genres": ["Comedy"], "micro_tags": []},
        {"id": "4", "title": "D", "genres": ["Comedy"], "micro_tags": []},
    ]
    engine = AkinetixEngine(mock_catalog_service, rng=random.Random(0))
    state = engine.start_game(db, mode="classical")
    # 'Action' et 'Comedy' splittent 2/2 (EIG max) ; 'Western' 1/3 est hors bande.
    assert state.current_attr in {"genre:Action", "genre:Comedy"}


def test_selection_scores_full_pool_no_truncation(mock_catalog_service):
    """Le meilleur attribut est choisi même au-delà des 200 premiers (ex-[:200]).

    Le remplissage vient du lexique lui-même, pas de noms inventés : le pool
    n'accepte plus que des étiquettes posables, donc un « tag:junk_042 » n'y
    entrerait pas et la troncature ne serait plus testée. Le split parfait est
    porté par l'étiquette qui arrive **dernière** dans l'ordre alphabétique.
    """
    import random

    from core.domain.services.akinetix import lexicon

    tags = sorted({lexicon.canonical("tag", label) for label in lexicon.TAGS})
    genres = sorted({lexicon.canonical("genre", label) for label in lexicon.GENRES})
    split = tags[-1]
    # C et D portent chacune une étiquette : une fiche sans aucun attribut est
    # écartée du catalogue, et le split ne serait plus 2/4 mais 2/2.
    filler_c, filler_d = tags[0], tags[1]
    junk = [t for t in tags if t not in {split, filler_c, filler_d}]
    assert len(junk) + len(genres) > 200, "le pool doit dépasser l'ancienne coupe"

    db = [
        {"id": "1", "title": "A", "genres": genres, "micro_tags": junk + [split]},
        {"id": "2", "title": "B", "genres": [], "micro_tags": [split]},
        {"id": "3", "title": "C", "genres": [], "micro_tags": [filler_c]},
        {"id": "4", "title": "D", "genres": [], "micro_tags": [filler_d]},
    ]
    engine = AkinetixEngine(mock_catalog_service, rng=random.Random(0))
    state = engine.start_game(db, mode="classical")
    assert state.current_attr == f"tag:{split}"


def test_selection_excludes_asked_attributes(mock_catalog_service, sample_db):
    import random

    engine = AkinetixEngine(mock_catalog_service, rng=random.Random(0))
    state = engine.start_game(sample_db, mode="classical")
    first = state.current_attr
    new_state = engine.process_answer(sample_db, state, "OUI", mode="classical")
    if not new_state.game_over:
        assert new_state.current_attr != first


class TestAucuneQuestionVideNAtteintLeJoueur:
    """Le formateur rend ``None`` pour ce qu'il ne sait pas dire en français.

    Ce refus est ce qui empêche l'anglais brut de fuiter, mais il ouvre un
    chemin : si le moteur recopiait ce ``None`` dans ``current_q``, l'écran du
    joueur afficherait un vide au lieu d'une question. Les deux cas où le moteur
    n'a pas d'attribut à poser doivent produire une phrase.
    """

    def test_a_catalog_without_any_askable_attribute_still_speaks(self, engine):
        """Aucune fiche exploitable : le moteur annonce, il ne se tait pas."""
        mute_db = [{"id": "1", "title": "Sans attribut", "genres": ["Genre Inconnu"]}]
        state = engine.start_game(mute_db, mode="classical")
        assert isinstance(state.current_q, str) and state.current_q

    def test_the_rl_action_space_holds_only_askable_attributes(self, sample_db):
        """Le mode RL construit son espace d'action à part : même exigence."""
        from core.domain.services.akinetix import lexicon
        from core.domain.services.akinetix_rl_env import AkinetixRLEnvironment

        env = AkinetixRLEnvironment(sample_db)
        for attribute in env.attributes:
            assert lexicon.is_askable(attribute), attribute

    def test_an_rl_game_asks_a_real_question(self, engine, sample_db):
        state = engine.start_game(sample_db, mode="rl")
        assert isinstance(state.current_q, str) and state.current_q


def test_the_opening_question_can_use_fine_attributes(mock_catalog_service):
    """Asymétrie notée dans le TODO (2026-08-16) : `_start_classical_game`
    appelait `_propose_classical_question(items, attributes, probs, set())`
    SANS `fine_attributes`, alors que tous les tours suivants les passent —
    l'ouverture était choisie sur un pool amputé de l'espace `fine:`. Ici les
    deux œuvres ne se distinguent QUE par un attribut fin : la seule question
    qui partage le catalogue est `fine:has_mecha`, et l'ouverture doit pouvoir
    la poser."""
    mock_catalog_service.get_akinetix_attributes.return_value = {
        "1": {"has_mecha": True},
        "2": {"has_mecha": False},
    }
    engine = AkinetixEngine(mock_catalog_service)
    db = [
        {"id": "1", "title": "Gundam", "genres": ["Action"]},
        {"id": "2", "title": "Baki", "genres": ["Action"]},
    ]

    state = engine.start_game(db, mode="classical")

    assert state.current_attr == "fine:has_mecha"
