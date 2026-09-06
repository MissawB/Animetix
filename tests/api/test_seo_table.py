import logging

from animetix.seo.table import (
    _compose_title,
    clear_locale_caches,
    load_table,
    lookup,
)


def test_the_table_is_read_from_the_frontend_locales():
    table = load_table("fr")
    assert "/explore/" in table
    assert table["/explore/"]["title"]


def test_a_declared_path_returns_its_written_copy():
    title, description = lookup("/explore/", "fr")
    assert title == load_table("fr")["/explore/"]["title"]
    assert description == load_table("fr")["/explore/"]["description"]


def test_the_two_languages_do_not_return_the_same_copy():
    assert lookup("/explore/", "fr") != lookup("/explore/", "en")


def test_an_undeclared_path_composes_a_distinct_title_from_its_last_segment():
    title, _ = lookup("/lab/liquid-neural-networks/", "fr")
    assert title == "Liquid Neural Networks — Animetix"


def test_the_composed_description_depends_on_the_section_not_on_the_page():
    _, lab = lookup("/lab/quantum/", "fr")
    _, other_lab = lookup("/lab/synaptic/", "fr")
    _, social = lookup("/social/nexus/", "fr")
    assert lab == other_lab  # même section, même phrase
    assert lab != social  # sections différentes, phrases différentes
    assert len(lab) >= 60


def test_the_home_path_has_no_segment_to_compose_from():
    """Le sujet de ce test est le COMPOSEUR, pas `lookup`.

    Il passait par `lookup("/")` tant que « / » n'avait pas de copie rédigée.
    Depuis que la copie du palier 1 existe, `lookup` sert (correctement) cette
    copie et ne compose plus rien : le test ne mesurait donc plus le repli
    qu'il nomme. Il interroge maintenant `_compose_title` directement — ce qui
    le rend insensible à l'état de la table, donc plus fort qu'avant.
    """
    assert _compose_title("/") == "Animetix"


def test_the_home_path_serves_its_written_copy_rather_than_the_composed_title():
    title, description = lookup("/", "en")
    assert title == load_table("en")["/"]["title"]
    assert description == load_table("en")["/"]["description"]
    assert title != "Animetix"  # la copie rédigée, pas le repli composé


def test_the_table_is_read_once_and_memoised():
    first = load_table("fr")
    assert load_table("fr") is first


def test_an_unreadable_table_logs_the_failing_path_instead_of_failing_silently(
    settings, tmp_path, caplog, monkeypatch
):
    """`load_table` doit rester silencieux CÔTÉ COMPORTEMENT (repli sur `{}`)
    mais plus côté observabilité : une table illisible en prod (mauvais
    `SEO_LOCALES_DIR`) doit laisser une trace, pas seulement un `content=""`
    sur 77 pages. La lecture est mémoïsée par `lru_cache` : sans le vidage
    explicite, cet appel rendrait une valeur mise en cache par un test
    précédent au lieu de retraverser la branche `except`.

    `clear_locale_caches()` et non `load_table.cache_clear()` seul : depuis que
    `load_table` délègue la lecture du fichier à `load_document`, ne vider que
    le premier laisse le second servir le document d'un test précédent — aucune
    trace n'est émise et ce test passe au vert sans rien vérifier."""
    # Le logger "animetix" a `propagate=False` dans la config de l'app (voir
    # settings.LOGGING) : sans lever ça, caplog (accroché à la racine) ne
    # verrait jamais la trace. Même parade que
    # test_lazy_load_swallows_failure_by_default.
    monkeypatch.setattr(logging.getLogger("animetix"), "propagate", True)
    settings.SEO_LOCALES_DIR = str(tmp_path)  # pas de translation.json dedans
    clear_locale_caches()
    try:
        with caplog.at_level(logging.ERROR, logger="animetix.seo.table"):
            table = load_table("fr")
        assert table == {}
        assert len(caplog.records) == 1
        assert caplog.records[0].levelname == "ERROR"
        expected_path = str(tmp_path / "fr" / "translation.json")
        assert expected_path in caplog.text
    finally:
        clear_locale_caches()
