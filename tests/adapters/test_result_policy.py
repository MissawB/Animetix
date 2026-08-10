"""La table qui décide si un résultat vide est une réponse ou une panne.

Ces tests gardent surtout la COHÉRENCE de la table : une méthode ne peut pas
être dans les deux camps, ni nommer une méthode qui n'existe pas sur le port.
"""

import ast
import inspect

import pytest
from adapters.inference import fallback_adapter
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


def _method_names_routed_through_fallback_call() -> set[str]:
    """Les littéraux passés en 1er argument à `_fallback_call`, lus à la source.

    Lire le MODULE plutôt que la table est le seul moyen d'attraper le sens
    manquant : une méthode qu'on route sans l'avoir déclarée. Un appel dont le
    nom de méthode n'est pas un littéral serait invisible ici — il n'y en a
    aucun aujourd'hui, et en introduire un se verrait à la relecture.
    """
    tree = ast.parse(inspect.getsource(fallback_adapter))
    names: set[str] = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not node.args:
            continue
        func = node.func
        if not (isinstance(func, ast.Attribute) and func.attr == "_fallback_call"):
            continue
        first = node.args[0]
        assert isinstance(
            first, ast.Constant
        ), f"_fallback_call appelé avec un nom de méthode non littéral : {ast.dump(first)}"
        names.add(first.value)
    return names


def test_every_routed_method_is_declared():
    """Le sens inverse de `test_every_declared_method_exists_on_the_port`.

    Celui-là prouve « déclaré ⊆ port » ; celui-ci prouve « routé ⊆ déclaré ».
    Sans lui, une méthode passée à `_fallback_call` sans entrée dans la table
    reçoit `default_for(...) is None` à l'épuisement — le vide silencieux que
    tout ce module existe pour supprimer. C'est exactement ce qui était arrivé
    à `generate_image`.
    """
    routed = _method_names_routed_through_fallback_call()
    assert routed, "aucun appel à _fallback_call trouvé : le scan a dû casser"
    declared = EMPTY_IS_FAILURE | set(DEFAULT_WHEN_EXHAUSTED)
    assert sorted(routed - declared) == []


def test_default_for_returns_a_fresh_mutable():
    """Le défaut de `moderate_content` est un dict : le rendre tel quel
    laisserait un appelant qui le mute empoisonner la table pour tous les
    appels suivants du process."""
    first = default_for("moderate_content")
    first["is_safe"] = False
    assert default_for("moderate_content") == {"is_safe": True}


def test_default_for_unknown_method_is_none():
    assert default_for("rerank_documents") is None
