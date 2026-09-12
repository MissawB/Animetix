"""`get_vector` : lire UN embedding par sa clé, sans GPU. `None` = absent ;
une panne LÈVE (même contrat que `search_by_vector`)."""

from unittest.mock import MagicMock

import pytest
from adapters.persistence import pg_vector_store_adapter as mod
from core.domain.exceptions import InfrastructureError


@pytest.fixture
def collection(mocker):
    coll = MagicMock()
    mocker.patch.object(mod.vector_manager, "get_collection", return_value=coll)
    return coll


def test_returns_the_embedding_of_the_requested_id(collection):
    collection.get.return_value = {"ids": ["Character:42"], "embeddings": [[0.1, 0.2]]}
    out = mod.PgVectorStoreAdapter().get_vector("character_ccip_space", "Character:42")
    assert out == [0.1, 0.2]
    collection.get.assert_called_once_with(ids=["Character:42"], include=["embeddings"])


def test_returns_none_when_absent(collection):
    collection.get.return_value = {"ids": [], "embeddings": []}
    assert mod.PgVectorStoreAdapter().get_vector("character_ccip_space", "x") is None


def test_raises_infrastructure_error_on_failure(collection):
    collection.get.side_effect = RuntimeError("db down")
    with pytest.raises(InfrastructureError):
        mod.PgVectorStoreAdapter().get_vector("character_ccip_space", "x")
