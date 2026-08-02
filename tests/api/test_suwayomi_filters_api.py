import json
from unittest.mock import patch

import pytest
from django.core.cache import cache
from django.urls import reverse
from rest_framework.test import APIClient

TREE = [{"type": "checkbox", "position": 0, "name": "Has chapters", "default": False}]
SELECTION = [{"position": 9, "groupChange": {"position": 0, "triState": "INCLUDE"}}]


@pytest.fixture
def client():
    cache.clear()
    return APIClient()


@pytest.mark.django_db
def test_filters_are_public_and_returned(client):
    with patch(
        "adapters.persistence.suwayomi_adapter.SuwayomiAdapter.get_source_filters",
        return_value=TREE,
    ):
        res = client.get(reverse("api_suwayomi_filters"), {"source_id": "42"})
    assert res.status_code == 200
    assert res.data == TREE


@pytest.mark.django_db
def test_filters_require_a_source(client):
    assert client.get(reverse("api_suwayomi_filters")).status_code == 400


@pytest.mark.django_db
def test_search_forwards_the_selection(client):
    with patch(
        "adapters.persistence.suwayomi_adapter.SuwayomiAdapter.search_manga",
        return_value={"mangas": [], "hasNextPage": False},
    ) as spy:
        res = client.get(
            reverse("api_suwayomi_search"),
            {"source_id": "42", "filters": json.dumps(SELECTION)},
        )
    assert res.status_code == 200
    assert spy.call_args[0][3] == SELECTION


@pytest.mark.django_db
def test_a_malformed_selection_is_rejected_before_the_source_is_touched(client):
    with patch(
        "adapters.persistence.suwayomi_adapter.SuwayomiAdapter.search_manga"
    ) as spy:
        res = client.get(
            reverse("api_suwayomi_search"),
            {
                "source_id": "42",
                "filters": '[{"position": true, "triState": "INCLUDE"}]',
            },
        )
    assert res.status_code == 400
    spy.assert_not_called()


@pytest.mark.django_db
def test_two_selections_do_not_share_a_cached_last_page(client):
    """Sans l'empreinte dans la clé, un catalogue filtré réutiliserait pendant
    10 min la dernière page du catalogue non filtré."""
    calls = []

    def fake(self, source_id, query="", filters=None):
        calls.append(filters)
        return len(calls)

    with patch(
        "adapters.persistence.suwayomi_adapter.SuwayomiAdapter.find_last_page", fake
    ):
        first = client.get(reverse("api_suwayomi_last_page"), {"source_id": "42"})
        second = client.get(
            reverse("api_suwayomi_last_page"),
            {"source_id": "42", "filters": json.dumps(SELECTION)},
        )
        again = client.get(reverse("api_suwayomi_last_page"), {"source_id": "42"})

    assert first.data["lastPage"] == 1
    assert second.data["lastPage"] == 2
    # La 3e requête retombe sur l'entrée en cache de la 1re : 2 appels, pas 3.
    assert again.data["lastPage"] == 1
    assert len(calls) == 2


@pytest.mark.django_db
def test_an_empty_selection_keeps_the_pre_filters_cache_key(client):
    """Sans ce test, un séparateur surnuméraire rendrait orphelines toutes les
    entrées déjà en cache sans qu'aucune assertion ne bronche."""
    with patch(
        "adapters.persistence.suwayomi_adapter.SuwayomiAdapter.find_last_page",
        return_value=7,
    ):
        client.get(reverse("api_suwayomi_last_page"), {"source_id": "42"})

    # Exactement la clé d'avant ce chantier : f"suwayomi:lastpage:{source_id}:{query}".
    assert cache.get("suwayomi:lastpage:42:") == 7


@pytest.mark.django_db
def test_seek_letter_forwards_the_selection(client):
    with (
        patch(
            "adapters.persistence.suwayomi_adapter.SuwayomiAdapter.find_last_page",
            return_value=8,
        ),
        patch(
            "adapters.persistence.suwayomi_adapter.SuwayomiAdapter.find_page_for_letter",
            return_value=3,
        ) as spy,
    ):
        res = client.get(
            reverse("api_suwayomi_seek_letter"),
            {"source_id": "42", "letter": "M", "filters": json.dumps(SELECTION)},
        )
    assert res.status_code == 200
    assert spy.call_args[0][4] == SELECTION
