from unittest.mock import patch

from adapters.persistence.suwayomi_adapter import SuwayomiAdapter

PAGE = {"fetchSourceManga": {"hasNextPage": False, "mangas": [{"id": 1, "title": "A"}]}}
SELECTION = [{"position": 9, "groupChange": {"position": 0, "triState": "INCLUDE"}}]


def _vars_of(query="", filters=None):
    with patch.object(SuwayomiAdapter, "_query", return_value=PAGE) as spy:
        SuwayomiAdapter().search_manga("42", query, 1, filters)
    return spy.call_args[0][1]


def test_no_query_and_no_filter_still_browses_the_popular_list():
    assert _vars_of()["type"] == "POPULAR"


def test_a_selection_forces_search_even_without_a_query():
    """`POPULAR` IGNORE les filtres — mesuré sur la source : le catalogue
    revient inchangé. Rester en POPULAR afficherait « Filtres (3) » au-dessus
    de résultats non filtrés, sans la moindre erreur."""
    sent = _vars_of(query="", filters=SELECTION)
    assert sent["type"] == "SEARCH"
    assert sent["filters"] == SELECTION


def test_a_query_alone_keeps_search():
    assert _vars_of(query="naruto")["type"] == "SEARCH"


def test_filters_are_absent_from_the_variables_when_empty():
    """Ni [] ni {} : `None`, pour que la requête reste celle d'aujourd'hui."""
    assert _vars_of()["filters"] is None


def test_last_page_seek_carries_the_selection():
    # `hasNextPage` doit varier, sinon la boucle exponentielle sort au premier
    # tour et la boucle BINAIRE n'est jamais exercée : le test ne prouverait
    # alors rien sur la moitié du code qu'il est censé couvrir.
    def fake(_source_id, _query, page, _filters=None):
        return {"hasNextPage": page < 5}

    with patch.object(SuwayomiAdapter, "search_manga", side_effect=fake) as spy:
        SuwayomiAdapter().find_last_page("42", "", SELECTION)

    # Exponentielle (pages 1, 2, 4, 8) PUIS binaire (6, 5) : bien plus d'un appel.
    assert len(spy.call_args_list) > 3
    assert all(call.args[3] == SELECTION for call in spy.call_args_list)


def test_letter_seek_carries_the_selection():
    with patch.object(
        SuwayomiAdapter, "search_manga", return_value={"mangas": [{"title": "Zorro"}]}
    ) as spy:
        SuwayomiAdapter().find_page_for_letter("42", "", "M", 8, SELECTION)
    assert spy.call_args_list, "le seek doit interroger la source"
    assert all(call.args[3] == SELECTION for call in spy.call_args_list)
