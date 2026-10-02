"""L'indice « Description » du mode classique, dans la langue de l'interface.

Demande du 2026-10-02 : la description était en anglais pour un joueur en
français. L'indice prenait d'abord `description` (synopsis AniList, anglais)
et ne tombait sur `synopsis_fr` (traduit par `translate_synopses`) qu'en
dernier recours.
"""

from animetix.presenters import GamePresenter

FR = "Une elfe survit à ses compagnons de route."
EN = "An elf outlives her former party."


def _desc(secret, language):
    hints = GamePresenter.format_classic_hints(
        secret,
        guess_count=99,
        revealed_ids=["desc"],
        hint_config=["desc"],
        language=language,
    )
    return hints["desc"]["value"]


def test_a_french_player_reads_the_french_synopsis():
    assert _desc({"title": "Frieren", "description": EN, "synopsis_fr": FR}, "fr") == FR


def test_an_english_player_reads_the_english_synopsis():
    assert _desc({"title": "Frieren", "description": EN, "synopsis_fr": FR}, "en") == EN


def test_a_missing_translation_falls_back_to_the_other_language():
    assert _desc({"title": "Frieren", "description": EN}, "fr") == EN
    assert _desc({"title": "Frieren", "synopsis_fr": FR}, "en") == FR


def test_the_language_defaults_to_the_active_django_language():
    from django.utils import translation

    with translation.override("fr"):
        assert _desc({"title": "F", "description": EN, "synopsis_fr": FR}, None) == FR
    with translation.override("en"):
        assert _desc({"title": "F", "description": EN, "synopsis_fr": FR}, None) == EN
