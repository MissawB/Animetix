import pytest
from animetix.seo.resolver import ALIASES, resolve, split_language
from animetix.seo.table import lookup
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
    meta = resolve("/fr/about/", "fr")
    assert meta.robots == "index,follow"
    assert meta.canonical == "https://animetix.xyz/fr/about/"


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


def test_every_static_path_resolves_as_indexable():
    for path in STATIC_PATHS:
        assert resolve(f"/fr{path}", "fr").robots == "index,follow", path


def test_a_static_path_shaped_like_a_media_page_is_resolved_without_touching_the_database(
    db, django_assert_num_queries
):
    # /media/manga/library/ a exactement la forme qu'attend MEDIA_PATH_RE
    # d'une fiche d'œuvre (media_type="manga", external_id="library"), alors
    # que c'est une page statique déclarée. Si resolve() consultait
    # resolve_media() avant STATIC_PATHS, la justesse reposerait sur la
    # sensibilité à la casse du moteur SQL entre "manga" et "Manga" --
    # correcte par accident sur Postgres/SQLite, pas garantie ailleurs (une
    # collation insensible à la casse ferait correspondre une œuvre réelle
    # et cette page statique servirait son titre/JSON-LD au hasard). Le
    # résolveur doit trancher les chemins déclarés sans interroger la base.
    expected_title, _ = lookup("/media/manga/library/", "fr")
    with django_assert_num_queries(0):
        meta = resolve("/fr/media/manga/library/", "fr")
    assert meta.title == expected_title
    # Sans corps serveur, la page reste hors de l'index (refus AdSense du
    # 2026-09-24) — mais toujours résolue comme page, jamais comme fiche.
    assert meta.robots == "noindex,follow"


def test_an_alias_points_its_canonical_at_the_real_page():
    meta = resolve("/fr/power-station/", "fr")
    assert meta.canonical == "https://animetix.xyz/fr/pricing/"
    # Un alias transfère le signal ; il ne le jette pas.
    assert meta.robots == "index,follow"


def test_alias_targets_are_real_pages_and_aliases_are_known_exclusions():
    from animetix.sitemaps import PUBLIC_PATHS

    for alias, target in ALIASES.items():
        assert target in PUBLIC_PATHS, alias
        assert alias in EXCLUDED_PATHS, alias


def test_an_alias_follows_the_index_decision_of_its_target():
    """`/lab/tot/` pointe vers une page sans corps serveur : il est donc en
    noindex comme elle ; `/power-station/` pointe vers `/pricing/`, indexable."""
    assert resolve("/fr/lab/tot/", "fr").robots == "noindex,follow"
    assert resolve("/fr/power-station/", "fr").robots == "index,follow"


def test_an_unknown_path_still_returns_usable_metadata():
    meta = resolve("/fr/this/does/not/exist/", "fr")
    assert meta.title
    assert meta.description
    assert meta.robots == "noindex,follow"
