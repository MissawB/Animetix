"""`optional_kwargs` ne passe un kwarg optionnel que si la méthode le déclare.

Reproduit à l'identique la règle que trois blocs de `fallback_adapter`
écrivaient à la main (`if "include_logprobs" in sig.parameters`), mais en
mettant la réponse en cache sur la fonction non liée.
"""

import inspect
from unittest.mock import MagicMock

from adapters.inference.call_conventions import optional_kwargs


class Declares:
    def generate(self, prompt, include_logprobs=False):
        return prompt


class SwallowsKwargs:
    def generate(self, prompt, **kwargs):
        return prompt


def test_kwarg_passed_when_declared():
    assert optional_kwargs(Declares(), "generate", include_logprobs=True) == {
        "include_logprobs": True
    }


def test_kwarg_dropped_when_only_var_kwargs():
    # **kwargs ne DÉCLARE aucun paramètre nommé : même règle qu'avant.
    assert optional_kwargs(SwallowsKwargs(), "generate", include_logprobs=True) == {}


def test_unknown_method_yields_nothing():
    assert optional_kwargs(Declares(), "no_such_method", include_logprobs=True) == {}


def test_signature_is_computed_once_per_class(monkeypatch):
    """La classe est définie ICI : `_PARAM_CACHE` est global au module, donc
    une classe partagée avec les autres tests serait déjà amorcée et ce test
    compterait zéro appel."""

    class OnlyUsedHere:
        def generate(self, prompt, include_logprobs=False):
            return prompt

    calls = []
    real_signature = inspect.signature

    def counting_signature(obj, *args, **kwargs):
        calls.append(obj)
        return real_signature(obj, *args, **kwargs)

    monkeypatch.setattr(
        "adapters.inference.call_conventions.inspect.signature", counting_signature
    )
    a, b = OnlyUsedHere(), OnlyUsedHere()
    optional_kwargs(a, "generate", include_logprobs=True)
    optional_kwargs(b, "generate", include_logprobs=True)
    optional_kwargs(a, "generate", include_logprobs=False)
    assert len(calls) == 1


def test_mocks_do_not_share_a_cache_entry():
    """Une clé sur `type(adapter)` ferait partager UNE entrée à tous les Mock du
    dépôt, et changerait en silence ce que les tests exercent."""
    permissive = MagicMock()
    optional_kwargs(permissive, "generate", include_logprobs=True)

    strict = MagicMock()
    strict.generate = lambda prompt, system_prompt="s": prompt
    assert optional_kwargs(strict, "generate", include_logprobs=True) == {}
