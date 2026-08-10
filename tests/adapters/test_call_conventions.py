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


def test_instance_attributes_do_not_share_a_cache_entry():
    """Une méthode posée sur l'INSTANCE ne doit pas être mise en cache sur la
    classe : deux instances de la même classe peuvent porter deux signatures.

    Ce que l'assertion distingue : sous une clé de cache posée sur
    `type(adapter)`, `permissive` amorcerait l'entrée avec sa propre signature
    — qui DÉCLARE `include_logprobs` — et `strict`, de la même classe, la
    relirait au lieu de lire la sienne. `optional_kwargs` rendrait alors
    `{"include_logprobs": True}` pour une méthode qui ne l'accepte pas (donc
    `TypeError` à l'appel), et le `== {}` ci-dessous vire au rouge. Vérifié par
    mutation le 2026-08-10.

    `permissive` doit DÉCLARER le kwarg pour que ce soit vrai : avec une amorce
    dont la signature ne le contient pas, l'entrée partagée serait inoffensive
    et le test passerait dans les deux mondes.
    """

    class SameClass:
        pass

    permissive = SameClass()
    permissive.generate = lambda prompt, include_logprobs=False: prompt
    optional_kwargs(permissive, "generate", include_logprobs=True)

    strict = SameClass()
    strict.generate = lambda prompt, system_prompt="s": prompt
    assert optional_kwargs(strict, "generate", include_logprobs=True) == {}


def test_a_mock_reads_its_own_signature():
    """Les `Mock` ne sont PAS le cas dangereux, contrairement à ce que
    `call_conventions` affirmait : `unittest.mock` fabrique une sous-classe par
    instance (`type(MagicMock()) is not type(MagicMock())`, vérifié le
    2026-08-10), donc une clé sur le type ne les ferait jamais se partager une
    entrée. Ce test ne garde donc pas le cache — il garde le fait qu'un mock
    dont on pose `generate` sur l'instance est bien lu à sa propre signature,
    ce dont dépendent les mocks d'adaptateurs du reste de la suite."""
    strict = MagicMock()
    strict.generate = lambda prompt, system_prompt="s": prompt
    assert optional_kwargs(strict, "generate", include_logprobs=True) == {}

    permissive = MagicMock()
    permissive.generate = lambda prompt, include_logprobs=False: prompt
    assert optional_kwargs(permissive, "generate", include_logprobs=True) == {
        "include_logprobs": True
    }
