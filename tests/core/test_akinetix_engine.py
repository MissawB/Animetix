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
    assert "tag:ninja" in attrs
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
    """4 items : 'genre:Moitie' splitte 2/2, 'genre:Rare' 1/3 -> EIG choisit 2/2."""
    import random

    db = [
        {"id": "1", "title": "A", "genres": ["Moitie", "Rare"], "micro_tags": []},
        {"id": "2", "title": "B", "genres": ["Moitie"], "micro_tags": []},
        {"id": "3", "title": "C", "genres": ["Autre"], "micro_tags": []},
        {"id": "4", "title": "D", "genres": ["Autre"], "micro_tags": []},
    ]
    engine = AkinetixEngine(mock_catalog_service, rng=random.Random(0))
    state = engine.start_game(db, mode="classical")
    # 'Moitie' et 'Autre' splittent 2/2 (EIG max) ; 'Rare' 1/3 est hors bande.
    assert state.current_attr in {"genre:Moitie", "genre:Autre"}


def test_selection_scores_full_pool_no_truncation(mock_catalog_service):
    """Le meilleur attribut est choisi même au-delà des 200 premiers (ex-[:200])."""
    import random

    # 210 tags junk portés chacun par le seul item 1 (EIG quasi nul, tries
    # avant 'zz_split' dans l'ordre alphabétique), plus un split parfait 2/4
    # nommé pour arriver en dernier.
    junk = [f"junk_{i:03d}" for i in range(210)]
    db = [
        {"id": "1", "title": "A", "genres": [], "micro_tags": junk + ["zz_split"]},
        {"id": "2", "title": "B", "genres": [], "micro_tags": ["zz_split"]},
        {"id": "3", "title": "C", "genres": [], "micro_tags": ["misc_a"]},
        {"id": "4", "title": "D", "genres": [], "micro_tags": ["misc_b"]},
    ]
    engine = AkinetixEngine(mock_catalog_service, rng=random.Random(0))
    state = engine.start_game(db, mode="classical")
    assert state.current_attr == "tag:zz_split"


def test_selection_excludes_asked_attributes(mock_catalog_service, sample_db):
    import random

    engine = AkinetixEngine(mock_catalog_service, rng=random.Random(0))
    state = engine.start_game(sample_db, mode="classical")
    first = state.current_attr
    new_state = engine.process_answer(sample_db, state, "OUI", mode="classical")
    if not new_state.game_over:
        assert new_state.current_attr != first
