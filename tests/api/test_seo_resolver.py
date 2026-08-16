import pytest
from animetix.seo.resolver import ALIASES, resolve, split_language
from animetix.sitemaps import EXCLUDED_PATHS, STATIC_PATHS


@pytest.mark.parametrize(
    "given,expected",
    [
        ("/fr/explore/", ("fr", "/explore/")),
        ("/en/explore/", ("en", "/explore/")),
        ("/fr/", ("fr", "/")),
        ("/explore/", ("fr", "/explore/")),  # sans préfixe : langue par défaut
    ],
)
def test_the_language_prefix_is_split_off_the_path(given, expected):
    assert split_language(given) == expected


def test_a_declared_page_is_indexable_and_canonical_to_itself():
    meta = resolve("/fr/explore/", "fr")
    assert meta.robots == "index,follow"
    assert meta.canonical == "https://animetix.xyz/fr/explore/"


def test_both_languages_are_declared_as_alternates_with_x_default_on_french():
    meta = resolve("/en/explore/", "en")
    assert meta.alternates == {
        "fr": "https://animetix.xyz/fr/explore/",
        "en": "https://animetix.xyz/en/explore/",
        "x-default": "https://animetix.xyz/fr/explore/",
    }


def test_an_undeclared_path_is_noindex_by_default():
    # Liste blanche : ce qui n'est pas déclaré n'est pas indexé. Une page
    # ajoutée demain est privée tant que personne ne l'a déclarée.
    meta = resolve("/fr/notifications/", "fr")
    assert meta.robots == "noindex,follow"


def test_every_static_path_resolves_as_indexable(db):
    # `db` : deux chemins statiques (`/media/manga/library/`,
    # `/media/manga/offline/`) ont la forme d'une fiche pour MEDIA_PATH_RE et
    # passent donc par `resolve_media`, qui interroge la base (aucune ligne
    # "manga" en minuscules n'existe -> None -> repli sur STATIC_PATHS).
    for path in STATIC_PATHS:
        assert resolve(f"/fr{path}", "fr").robots == "index,follow", path


def test_an_alias_points_its_canonical_at_the_real_page():
    meta = resolve("/fr/power-station/", "fr")
    assert meta.canonical == "https://animetix.xyz/fr/pricing/"
    # Un alias transfère le signal ; il ne le jette pas.
    assert meta.robots == "index,follow"


def test_alias_targets_are_real_pages_and_aliases_are_known_exclusions():
    for alias, target in ALIASES.items():
        assert target in STATIC_PATHS, alias
        assert alias in EXCLUDED_PATHS, alias


def test_an_unknown_path_still_returns_usable_metadata():
    meta = resolve("/fr/this/does/not/exist/", "fr")
    assert meta.title
    assert meta.description
    assert meta.robots == "noindex,follow"
