"""La table qui décide si un résultat vide est une réponse ou une panne.

Ces tests gardent surtout la COHÉRENCE de la table : une méthode ne peut pas
être dans les deux camps, ni nommer une méthode qui n'existe pas sur le port.
"""

import pytest
from adapters.inference.result_policy import (
    DEFAULT_WHEN_EXHAUSTED,
    EMPTY_IS_FAILURE,
    FAILURE_HINT,
    default_for,
    is_empty,
)
from core.ports.inference_port import InferencePort


@pytest.mark.parametrize("value", [None, [], {}, "", b"", set()])
def test_empty_values_are_empty(value):
    assert is_empty(value) is True


@pytest.mark.parametrize("value", [0.0, 0, False, [0.0], {"a": 1}, "x", b"\x00"])
def test_non_sized_falsy_values_are_not_empty(value):
    """`not value` serait faux ici : `calculate_visual_similarity` rend
    légitimement `0.0` — « ces deux choses ne se ressemblent pas » est une
    réponse, pas un vide."""
    assert is_empty(value) is False


def test_the_two_camps_are_disjoint():
    assert not (EMPTY_IS_FAILURE & set(DEFAULT_WHEN_EXHAUSTED))


def test_every_declared_method_exists_on_the_port():
    declared = EMPTY_IS_FAILURE | set(DEFAULT_WHEN_EXHAUSTED) | set(FAILURE_HINT)
    missing = [name for name in declared if not hasattr(InferencePort, name)]
    assert missing == []


def test_hints_only_describe_failing_methods():
    assert set(FAILURE_HINT) <= EMPTY_IS_FAILURE


def test_default_for_returns_a_fresh_mutable():
    """Le défaut de `moderate_content` est un dict : le rendre tel quel
    laisserait un appelant qui le mute empoisonner la table pour tous les
    appels suivants du process."""
    first = default_for("moderate_content")
    first["is_safe"] = False
    assert default_for("moderate_content") == {"is_safe": True}


def test_default_for_unknown_method_is_none():
    assert default_for("rerank_documents") is None
