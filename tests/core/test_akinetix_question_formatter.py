"""Les questions posées au joueur doivent être du français, pas du gabarit.

Deux défauts mesurés le 2026-08-27 sur le formateur servi, et que ces tests
épinglent :

- le **vocabulaire du catalogue est anglais** (AniList, IGDB, TMDB), et il était
  recopié tel quel dans une phrase française : « Y a-t-il une dimension Slice of
  Life ? », « Ça parle de « Primarily Female Cast » ? » ;
- un gabarit ``fine`` était **sans sujet grammatical** : le trait
  ``est_une_fille`` produisait la question « Est une fille ? ».

Le premier est un garde de non-régression : il balaie le vocabulaire source
entier et échoue dès qu'un terme anglais peut atteindre le joueur.
"""

import random

import pytest

from core.domain.services.akinetix import lexicon
from core.domain.services.akinetix.question_formatter import (
    QuestionFormatter,
    is_valid_micro_tag,
)

# Assez de tirages pour visiter toutes les variantes d'un espace : le gabarit
# est tiré au hasard à chaque appel, un tirage unique ne prouve rien.
DRAWS = 60


@pytest.fixture
def formatter():
    return QuestionFormatter()


def all_variants(formatter, attribute):
    """Toutes les formulations distinctes que le formateur peut rendre."""
    random.seed(1789)
    return {formatter.format(attribute) for _ in range(DRAWS)}


class TestNoEnglishReachesThePlayer:
    """Aucun terme du vocabulaire source ne doit apparaître dans une question."""

    @pytest.mark.parametrize(
        "attribute",
        [
            "genre:Slice of Life",
            "genre:Role-playing (RPG)",
            "tag:Primarily Female Cast",
            "tag:Coming of Age",
            "theme:Science fiction",
            "theme:Open world",
        ],
    )
    def test_a_known_english_label_is_rendered_in_french(self, formatter, attribute):
        english = attribute.split(":", 1)[1]
        for question in all_variants(formatter, attribute):
            assert english not in question, f"anglais brut servi : {question!r}"

    @pytest.mark.parametrize("space", ["genre", "tag", "theme"])
    def test_every_translatable_label_has_an_entry(self, space):
        """Le lexique est la seule porte : un espace vide passerait le test ci-dessus."""
        assert lexicon.TABLES[space], f"lexique {space} vide"

    def test_the_whole_source_vocabulary_is_swept(self, formatter):
        """Garde de non-régression : chaque entrée du lexique, dans chaque variante.

        L'assertion négative saute les emprunts que le français a adoptés tels
        quels — « isekai », « cyberpunk », « MOBA » : leur traduction *contient*
        l'étiquette source, et exiger sa disparition exigerait de les traduire
        en quelque chose qu'aucun joueur ne dit.
        """
        for space, table in lexicon.TABLES.items():
            for english, french in table.items():
                borrowed = english.strip().lower() in french.lower()
                for question in all_variants(formatter, f"{space}:{english}"):
                    if not borrowed:
                        assert (
                            english not in question
                        ), f"{space}:{english} sert encore l'anglais : {question!r}"
                    assert (
                        french in question
                    ), f"{space}:{english} ne sert pas sa traduction : {question!r}"

    def test_an_untranslated_label_is_refused_rather_than_served_in_english(
        self, formatter
    ):
        """Hors lexique, il n'y a pas de question — pas une question anglaise."""
        assert formatter.format("tag:Some Unlisted Tag") is None

    def test_a_studio_keeps_its_proper_noun(self, formatter):
        """Un studio n'est pas traduisible : « C'est signé MADHOUSE ? » va bien."""
        for question in all_variants(formatter, "studio:MADHOUSE"):
            assert "MADHOUSE" in question


class TestEveryQuestionIsAWellFormedSentence:
    @pytest.mark.parametrize(
        "attribute",
        [
            "fine:est_une_fille",
            "fine:pilote_un_mecha",
            "fine:est_le_plus_fort_de_l_humanite",
        ],
    )
    def test_a_fine_trait_always_carries_a_subject(self, formatter, attribute):
        """« Est une fille ? » n'a pas de sujet : le gabarit nu est supprimé."""
        trait = attribute.split(":", 1)[1].replace("_", " ")
        for question in all_variants(formatter, attribute):
            assert not question.lower().startswith(
                trait
            ), f"question sans sujet : {question!r}"

    @pytest.mark.parametrize(
        ("attribute", "expected"),
        [
            ("fine:est_un_garcon", "est un garçon"),
            ("fine:est_un_lyceen", "est un lycéen"),
            ("fine:possede_des_super_pouvoirs", "possède des super-pouvoirs"),
            ("fine:porte_une_epee", "porte une épée"),
            ("fine:affronte_des_demons", "affronte des démons"),
            ("fine:evolue_dans_un_autre_monde", "évolue dans un autre monde"),
            ("fine:est_le_plus_fort_de_l_humanite", "est le plus fort de l'humanité"),
        ],
    )
    def test_a_fine_trait_is_spelled_in_real_french(
        self, formatter, attribute, expected
    ):
        """Les clés du jeu de traits sont en ASCII : « porte une epee » se lit mal.

        Elles sont treize en tout et décrivent le personnage — les traduire n'est
        pas une option coûteuse, et les servir telles quelles était le second
        défaut de phrasé après le vocabulaire anglais du catalogue.
        """
        for question in all_variants(formatter, attribute):
            assert expected in question, question

    def test_an_unlisted_fine_trait_is_still_asked(self, formatter):
        """Contrairement aux tags, un trait inconnu ne disparaît pas.

        Il est déjà écrit en français dans le jeu de données ; le perdre coûterait
        du pouvoir discriminant sans rien gagner en lisibilité. Les élisions
        écrasées par le snake_case sont rendues au passage.
        """
        question = formatter.format("fine:vient_d_une_ile_lointaine")
        assert question is not None
        assert "vient d'une ile lointaine" in question

    def test_a_fine_trait_never_says_il_slash_elle(self, formatter):
        """« Dirais-tu qu'il/elle… » ne se prononce pas."""
        for question in all_variants(formatter, "fine:pilote_un_mecha"):
            assert "il/elle" not in question

    @pytest.mark.parametrize(
        "attribute",
        [
            "genre:Action",
            "tag:Coming of Age",
            "theme:Open world",
            "studio:MADHOUSE",
            "era:dans les années 2010",
            "origin:adaptée d'un manga",
            "format:un film",
            "length:moins de 13 épisodes",
            "platform:Nintendo",
            "fine:est_une_fille",
        ],
    )
    def test_a_question_ends_with_a_question_mark(self, formatter, attribute):
        for question in all_variants(formatter, attribute):
            assert question.endswith("?"), question

    def test_an_era_reads_as_french(self, formatter):
        """« Ça date dans les années 2010 » : on date *de*, pas *dans*."""
        for question in all_variants(formatter, "era:dans les années 2010"):
            assert "date dans" not in question, question

    def test_no_internal_identifier_ever_leaks(self, formatter):
        """Les vieux replis servaient « l'attribut fine:x est-il présent ? »."""
        assert formatter.format("attribut_sans_espace") is None
        assert formatter.format("espace_inconnu:valeur") is None
        assert formatter.format("") is None


class TestFicheDescriptorsAreNotQuestions:
    """Un tag qui décrit la *fiche* et non l'*œuvre* ne se répond pas."""

    @pytest.mark.parametrize(
        "tag",
        [
            "duringcreditsstinger",
            "aftercreditsstinger",
            "based on novel or book",
            "based on manga",
            "woman director",
        ],
    )
    def test_a_metadata_tag_is_rejected(self, tag):
        assert not is_valid_micro_tag(tag)

    @pytest.mark.parametrize("tag", ["Coming of Age", "Magic", "School"])
    def test_a_real_theme_survives(self, tag):
        assert is_valid_micro_tag(tag)
