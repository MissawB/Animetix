"""Quels kwargs optionnels une méthode d'adaptateur accepte-t-elle vraiment ?

`FallbackInferenceAdapter` appelle des adaptateurs aux signatures différentes :
certains acceptent `include_logprobs`, d'autres non, et passer un kwarg non
supporté est un `TypeError`. L'orchestrateur doit donc demander — il le
demandait avec `inspect.signature` à CHAQUE appel, dans trois blocs identiques.

Une signature est une propriété de la classe, pas de l'appel : la réponse est
mise en cache sur la fonction non liée.
"""

import inspect
from typing import Any, Callable, Dict, FrozenSet, Optional

_PARAM_CACHE: Dict[Callable[..., Any], FrozenSet[str]] = {}


def _params_of(func: Any) -> FrozenSet[str]:
    try:
        return frozenset(inspect.signature(func).parameters)
    except (TypeError, ValueError):
        # Objet non introspectable (built-in, C-extension) : on ne passe rien
        # d'optionnel plutôt que de risquer un TypeError à l'appel.
        return frozenset()


def _accepted(adapter: Any, method_name: str) -> FrozenSet[str]:
    unbound: Optional[Callable[..., Any]] = getattr(type(adapter), method_name, None)
    if unbound is None or not callable(unbound):
        # Non résolvable sur la classe : attribut posé sur l'instance, Mock,
        # functools.partial. On répond en direct et on NE MET PAS en cache : la
        # signature est alors une propriété de l'INSTANCE, pas de la classe.
        # Une clé sur `type(adapter)` ferait relire à deux instances de la même
        # classe la signature de celle qui a amorcé l'entrée, et pourrait donc
        # passer un kwarg que la seconde n'accepte pas (`TypeError` à l'appel).
        # Note : les `unittest.mock.Mock` ne sont PAS ce cas — `mock` fabrique
        # une sous-classe par instance, donc deux mocks ne partagent jamais un
        # `type` (vérifié 2026-08-10). Ils passent ici pour l'autre raison :
        # `getattr(type(mock), name)` ne résout rien.
        bound = getattr(adapter, method_name, None)
        return _params_of(bound) if bound is not None else frozenset()

    cached = _PARAM_CACHE.get(unbound)
    if cached is None:
        # La fonction non liée porte `self` en premier paramètre ; sans
        # importance, on ne fait qu'un test d'appartenance par nom.
        cached = _params_of(unbound)
        _PARAM_CACHE[unbound] = cached
    return cached


def optional_kwargs(
    adapter: Any, method_name: str, **candidates: Any
) -> Dict[str, Any]:
    """Ne garde que les candidats que cette méthode déclare nommément.

    Une méthode qui absorbe tout par `**kwargs` ne déclare aucun paramètre
    nommé : elle ne reçoit donc pas le kwarg optionnel. C'est exactement la
    règle qu'appliquaient les trois blocs manuels.
    """
    accepted = _accepted(adapter, method_name)
    return {k: v for k, v in candidates.items() if k in accepted}
