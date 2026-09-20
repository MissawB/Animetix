"""`MarketWikiView` : les données du marché pour le Wiki.

La vue réimportait exactement les mêmes modules dans son `except ImportError`
(« fallback if path is different ») : un repli qui refait le même geste ne
peut réussir que si le premier a réussi. Une seule importation, et un 404 qui
nomme le module manquant.
"""

import builtins
import sys
from unittest.mock import patch

import pytest
from rest_framework.test import APIClient


@pytest.fixture
def client():
    return APIClient()


@pytest.mark.django_db
def test_the_wiki_serves_both_markets(client):
    res = client.get("/api/v1/market/wiki/")
    assert res.status_code == 200
    body = res.json()
    assert set(body) == {"japanese", "french"}
    for market in body.values():
        assert set(market) == {"publishers", "distributors"}
        assert market["publishers"] and market["distributors"]


@pytest.mark.django_db
def test_a_missing_market_module_is_a_404_that_names_it(client):
    real_import = builtins.__import__

    def _no_french(name, *args, **kwargs):
        if name.startswith("pipeline.mlops.french_market_db"):
            raise ImportError("No module named 'pipeline.mlops.french_market_db'")
        return real_import(name, *args, **kwargs)

    sys.modules.pop("pipeline.mlops.french_market_db", None)
    with patch("builtins.__import__", side_effect=_no_french):
        res = client.get("/api/v1/market/wiki/")

    assert res.status_code == 404
    assert "french_market_db" in res.json()["error"]


def test_the_view_imports_its_data_once():
    """Garde textuelle contre le retour du faux repli."""
    import inspect

    from animetix.api import explore

    src = inspect.getsource(explore.MarketWikiView)
    assert src.count("from pipeline.mlops.french_market_db import") == 1
