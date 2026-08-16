from animetix.seo.table import _compose_title, load_table, lookup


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
