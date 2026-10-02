"""Les traits fins et l'univers de la partie.

Partie du 2026-10-02 en univers Anime : « Est-ce que ton personnage est un
garçon ? » alors qu'Akinetix devine une ŒUVRE. Les traits fins
(`akinetix_attributes.json`) sont dérivés des tags des œuvres (« male
protagonist » → `est_un_garcon`) : ils décrivent le PERSONNAGE PRINCIPAL.

Et le fichier est indexé par numéro AniList sans dire de quoi : en univers
Personnages, 527 personnages héritaient des traits de l'œuvre de même numéro
(Lelouch, n° 417, « est une fille » ; Killua, n° 27, « est un vampire »).
"""

from unittest.mock import MagicMock

from core.domain.services.akinetix.question_formatter import QuestionFormatter
from core.domain.services.akinetix_engine import AkinetixEngine
from core.domain.services.catalog_service import CatalogService

# Le fichier de prod tel qu'il est : traits d'ŒUVRES indexés par numéro.
WORK_TRAITS = {"417": {"est_une_fille": True, "utilise_la_magie": True}}


def _engine():
    catalog = MagicMock(spec=CatalogService)
    catalog.get_akinetix_attributes.return_value = WORK_TRAITS
    return AkinetixEngine(catalog)


def test_a_work_trait_is_asked_about_the_main_character():
    question = QuestionFormatter().format("fine:est_un_garcon", media_type="Anime")
    assert question is not None
    assert "personnage principal" in question or "protagoniste" in question
    assert "ton personnage" not in question.lower()
    assert "ton perso" not in question.lower()


def test_a_character_trait_is_asked_about_your_character():
    question = QuestionFormatter().format("fine:est_un_garcon", media_type="Character")
    assert question is not None
    assert "perso" in question.lower()
    assert "principal" not in question


def test_a_character_never_inherits_the_traits_of_the_work_with_the_same_id():
    engine = _engine()
    lelouch = {"id": "417", "name": "Lelouch Lamperouge", "genres": ["Drama"]}
    _, attributes = engine._prepare_classical_data(
        [lelouch], engine._fine_attributes("Character")
    )
    assert "fine:est_une_fille" not in attributes
    assert "fine:utilise_la_magie" not in attributes


def test_a_work_keeps_its_traits():
    engine = _engine()
    work = {"id": "417", "title": "Une œuvre", "genres": ["Drama"]}
    _, attributes = engine._prepare_classical_data(
        [work], engine._fine_attributes("Anime")
    )
    assert "fine:est_une_fille" in attributes


def test_the_universe_is_kept_in_the_game_state_and_phrases_the_questions():
    engine = _engine()
    db = [
        {"id": "417", "title": "A", "genres": ["Drama"]},
        {"id": "9", "title": "B", "genres": ["Action"]},
    ]
    state = engine.start_game(db, media_type="Anime")
    assert state.media_type == "Anime"
    state.current_attr = "genre:Drama"
    state.current_q = "q"
    state = engine.process_answer(db, state, "OUI")
    assert state.media_type == "Anime"
    for attr in (state.current_attr,):
        if attr and attr.startswith("fine:"):
            assert "ton perso" not in state.current_q.lower()


def test_the_universe_survives_the_session_between_two_turns():
    """`get_state` reconstruit l'état champ par champ depuis la session : sans
    relire l'univers, une partie Personnages redevenait « Anime » au 2e tour."""
    from core.domain.services.akinetix_service import AkinetixService

    class Port(dict):
        def get(self, key, default=None):
            return super().get(key, default)

        def set(self, key, value):
            self[key] = value

    port = Port(media_type="Character")
    service = AkinetixService(MagicMock(spec=CatalogService))
    assert service.get_state(port).media_type == "Character"
