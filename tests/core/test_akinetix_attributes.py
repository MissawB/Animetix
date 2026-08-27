"""Les axes de question dérivés du catalogue.

Mesuré le 2026-08-10 sur les quatre catalogues servis : le moteur n'exploitait
que six espaces de noms, dont deux vides, alors que les fiches portaient déjà
des champs très parlants — la source d'adaptation d'un anime, le format d'une
fiche « Movie », la longueur d'une série, les plateformes d'un jeu.

La règle de ces tests : un attribut n'entre que s'il fait une question qu'un
joueur peut **répondre** et qui **partage** le catalogue. Un attribut porté par
1 % des œuvres gonfle le pool sans rien trancher.
"""

import pytest
from core.domain.services.akinetix import attributes as attr


class TestSourceDAdaptation:
    """`source` : 6 valeurs, 54 % / 29 % / 11 % sur le catalogue anime."""

    @pytest.mark.parametrize(
        ("raw", "expected"),
        [
            ("MANGA", "origin:adaptée d'un manga"),
            ("LIGHT_NOVEL", "origin:adaptée d'un light novel"),
            ("ORIGINAL", "origin:une création originale"),
            ("VISUAL_NOVEL", "origin:adaptée d'un visual novel"),
            ("VIDEO_GAME", "origin:adaptée d'un jeu vidéo"),
        ],
    )
    def test_known_sources_become_a_ready_made_question(self, raw, expected):
        assert expected in attr.item_attribute_set({"source": raw}, {})

    def test_other_is_not_a_question(self):
        """« Autre » ne se demande pas : la question serait inrépondable."""
        assert attr.item_attribute_set({"source": "OTHER"}, {}) == set()

    def test_an_unknown_source_is_ignored_rather_than_guessed(self):
        assert attr.item_attribute_set({"source": "WEB_NOVEL_XYZ"}, {}) == set()


class TestFormat:
    """`format` : le catalogue « Movie » est à 79 % des séries."""

    def test_series_and_films_are_told_apart(self):
        assert "format:une série télévisée" in attr.item_attribute_set(
            {"format": "TV"}, {}
        )
        assert "format:un film" in attr.item_attribute_set({"format": "MOVIE"}, {})

    def test_an_unknown_format_is_ignored(self):
        assert attr.item_attribute_set({"format": "OVA_SPECIAL"}, {}) == set()


class TestLongueur:
    """`episode_count` brut donnerait « fait-il exactement 24 épisodes ? ».

    La moitié du catalogue anime est à 12 épisodes pile : seule une question
    par tranche est répondable.
    """

    @pytest.mark.parametrize(
        ("episodes", "expected"),
        [
            (1, "length:moins de 13 épisodes"),
            (12, "length:moins de 13 épisodes"),
            (13, "length:entre 13 et 26 épisodes"),
            (26, "length:entre 13 et 26 épisodes"),
            (27, "length:plus de 26 épisodes"),
            (1000, "length:plus de 26 épisodes"),
        ],
    )
    def test_episode_counts_fall_into_answerable_bands(self, episodes, expected):
        assert expected in attr.item_attribute_set({"episode_count": episodes}, {})

    def test_a_missing_or_absurd_count_yields_nothing(self):
        assert attr.item_attribute_set({"episode_count": 0}, {}) == set()
        assert attr.item_attribute_set({"episode_count": None}, {}) == set()
        assert attr.item_attribute_set({"episode_count": "beaucoup"}, {}) == set()


class TestPlateformes:
    """63 références de machines, dont « Satellaview ». On demande la FAMILLE.

    « Est-ce sorti sur Nintendo ? » se répond ; « sur New Nintendo 3DS ? » se
    cherche. Le regroupement est ce qui rend la question jouable.
    """

    @pytest.mark.parametrize(
        ("raw", "family"),
        [
            ("PlayStation 4", "PlayStation"),
            ("PlayStation Vita", "PlayStation"),
            ("Xbox Series X|S", "Xbox"),
            ("Xbox 360", "Xbox"),
            ("Nintendo Switch", "Nintendo"),
            ("Super Famicom", "Nintendo"),
            ("Game Boy Advance", "Nintendo"),
            ("Wii U", "Nintendo"),
            ("PC (Microsoft Windows)", "PC"),
            ("Mac", "PC"),
            ("Linux", "PC"),
            ("iOS", "mobile"),
            ("Android", "mobile"),
        ],
    )
    def test_machines_collapse_into_families_a_player_names(self, raw, family):
        assert f"platform:{family}" in attr.item_attribute_set({"platforms": [raw]}, {})

    def test_a_machine_outside_the_families_is_dropped(self):
        """Stadia, Amiga, Arcade : ni identitaires, ni répondables."""
        assert (
            attr.item_attribute_set({"platforms": ["Google Stadia", "Amiga"]}, {})
            == set()
        )

    def test_several_machines_of_one_family_give_one_question(self):
        result = attr.item_attribute_set(
            {"platforms": ["PlayStation 3", "PlayStation 4", "PlayStation 5"]}, {}
        )
        assert result == {"platform:PlayStation"}


class TestThemesAuBonEndroit:
    """Le défaut qui rendait l'espace `theme:` vide sur les quatre catalogues.

    Le moteur lisait `metadata.themes`. Le catalogue de jeux porte ses thèmes à
    la RACINE (`themes`), sur 498 fiches sur 500 : l'espace n'était pas vide
    faute de données, il était vide faute d'être lu au bon endroit.
    """

    def test_themes_at_the_root_are_read(self):
        assert "theme:Open world" in attr.item_attribute_set(
            {"themes": ["Open world"]}, {}
        )

    def test_themes_under_metadata_still_work(self):
        # « Mecha » servait ici d'exemple ; l'espace `theme:` vient d'IGDB, dont
        # le vocabulaire est fermé à 21 valeurs qui ne l'incluent pas. Depuis que
        # le lexique filtre le pool, un thème inventé ne se dérive plus — d'où
        # une étiquette réellement servie.
        assert "theme:Stealth" in attr.item_attribute_set(
            {"metadata": {"themes": ["Stealth"]}}, {}
        )

    def test_both_places_merge_without_duplicating(self):
        result = attr.item_attribute_set(
            {"themes": ["Action"], "metadata": {"themes": ["Action", "Horror"]}}, {}
        )
        assert result == {"theme:Action", "theme:Horror"}


class TestCeQuOnNAjoutePas:
    """Le casting d'un film : 2019 noms, aucun au-delà de 1 % du catalogue.

    C'est le piège exact de ce chantier — un champ riche qui gonfle le pool
    sans rien trancher, et dont les questions portent sur des seconds rôles que
    personne ne sait citer. Ce test fige le refus.
    """

    def test_cast_is_not_turned_into_questions(self):
        item = {"cast": ["Chris Pratt", "Zoe Saldaña", "Un Second Rôle"]}
        assert attr.item_attribute_set(item, {}) == set()


class TestCompatibiliteDesEspacesExistants:
    """Les six espaces d'origine doivent survivre au regroupement du code."""

    def test_every_original_namespace_still_derives(self):
        item = {
            "id": "42",
            "genres": ["Action"],
            "tags": ["ninja"],
            "studios": ["MAPPA"],
            "year": 2015,
        }
        result = attr.item_attribute_set(item, {"42": {"porte_une_epee": True}})
        assert result == {
            "genre:Action",
            # Le tag entre sous son étiquette canonique : « ninja » (TMDB) et
            # « Ninja » (AniList) sont la même question, et le pool n'en garde
            # qu'une.
            "tag:Ninja",
            "studio:MAPPA",
            "era:dans les années 2010",
            "fine:porte_une_epee",
        }

    def test_a_false_fine_attribute_is_not_claimed(self):
        result = attr.item_attribute_set({"id": "1"}, {"1": {"porte_une_epee": False}})
        assert result == set()


class TestFormulationDesNouveauxAxes:
    """Un axe sans tournure retombe sur « L'attribut … est-il présent ? ».

    C'est la fin de non-recevoir du formateur, et elle ferait passer un bon
    attribut pour une question illisible : chaque espace de noms doit avoir la
    sienne.
    """

    @pytest.fixture
    def formatter(self):
        from core.domain.services.akinetix.question_formatter import QuestionFormatter

        return QuestionFormatter()

    @pytest.mark.parametrize(
        ("attribute", "must_contain"),
        [
            ("origin:adaptée d'un manga", "adaptée d'un manga"),
            ("format:une série télévisée", "une série télévisée"),
            ("length:moins de 13 épisodes", "moins de 13 épisodes"),
            ("platform:Nintendo", "Nintendo"),
        ],
    )
    def test_every_new_namespace_has_its_own_phrasing(
        self, formatter, attribute, must_contain
    ):
        question = formatter.format(attribute)
        assert must_contain in question
        assert "L'attribut" not in question
        assert question.endswith("?")

    def test_no_namespace_is_left_without_a_template(self, formatter):
        """Balaye les espaces produits par le dérivateur, pas une liste à main."""
        from core.domain.services.akinetix import attributes as attr_module

        sample = {
            "id": "1",
            "genres": ["Action"],
            "tags": ["ninja"],
            "studios": ["MAPPA"],
            "themes": ["Open world"],
            "source": "MANGA",
            "format": "TV",
            "episode_count": 12,
            "platforms": ["Nintendo Switch"],
            "year": 2015,
        }
        derived = attr_module.item_attribute_set(
            sample, {"1": {"porte_une_epee": True}}
        )
        namespaces = {a.split(":", 1)[0] for a in derived}
        assert namespaces == {
            "genre",
            "tag",
            "studio",
            "theme",
            "origin",
            "format",
            "length",
            "platform",
            "era",
            "fine",
        }
        for attribute in derived:
            assert "L'attribut" not in formatter.format(attribute), attribute


class TestLePoolNeContientQueDuPosable:
    """Un attribut qui n'a pas de phrase française n'a rien à faire au pool.

    Le formateur rend désormais ``None`` plutôt qu'un repli en anglais ; si le
    pool laissait entrer une étiquette hors lexique, le moteur finirait par la
    choisir et la partie n'aurait plus de question à afficher. Le filtre est
    donc ici, à la construction, et pas seulement à l'affichage.
    """

    def test_an_untranslated_tag_never_enters(self):
        derived = attr.item_attribute_set(
            {"tags": ["Magic", "Some Unlisted Tag Nobody Wrote"]}, {}
        )
        assert derived == {"tag:Magic"}

    def test_a_fiche_descriptor_never_enters(self):
        """« Scène post-générique » décrit la fiche, pas l'œuvre."""
        assert (
            attr.item_attribute_set(
                {"tags": ["duringcreditsstinger", "based on novel or book"]}, {}
            )
            == set()
        )

    def test_a_mood_keyword_never_enters(self):
        """Deux joueurs ne répondent pas pareil à « est-ce intense ? »."""
        assert attr.item_attribute_set({"tags": ["intense", "amused"]}, {}) == set()

    def test_two_spellings_of_one_notion_are_one_question(self):
        """« Magic » et « magic » cohabitent au catalogue : une seule question."""
        assert attr.item_attribute_set({"tags": ["Magic", "magic"]}, {}) == {
            "tag:Magic"
        }

    def test_two_languages_of_one_genre_are_one_question(self):
        """Les genres arrivent en anglais d'AniList et en français de TMDB."""
        assert attr.item_attribute_set({"genres": ["Comedy", "Comédie"]}, {}) == {
            "genre:Comedy"
        }

    def test_an_untranslated_genre_or_theme_never_enters(self):
        assert (
            attr.item_attribute_set(
                {"genres": ["Genre Inexistant"], "themes": ["Theme Inexistant"]}, {}
            )
            == set()
        )

    def test_everything_the_pool_holds_can_be_asked(self):
        """Le garde de bout en bout : rien de dérivable n'est muet."""
        from core.domain.services.akinetix import lexicon
        from core.domain.services.akinetix.question_formatter import QuestionFormatter

        sample = {
            "id": 1,
            "genres": ["Action", "Comédie"],
            "tags": ["Magic", "magic", "intense", "Inconnu Total"],
            "studios": ["MADHOUSE"],
            "themes": ["Open world"],
            "source": "MANGA",
            "format": "TV",
            "episode_count": 12,
            "platforms": ["Nintendo Switch"],
            "year": 2015,
        }
        derived = attr.item_attribute_set(sample, {"1": {"porte_une_epee": True}})
        formatter = QuestionFormatter()
        for attribute in derived:
            assert lexicon.is_askable(attribute), attribute
            assert formatter.format(attribute) is not None, attribute
