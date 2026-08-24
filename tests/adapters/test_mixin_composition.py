"""Ce qui tient les découpages en mixins de `adapters/inference/`, c'est l'ORDRE
des bases — et rien ne le dit à la lecture.

Quatre adaptateurs du paquet sont composés de mixins (`unified` en hérite de
neuf). Deux fautes sont possibles à chaque découpage suivant, et toutes deux
sont SILENCIEUSES :

1. **Mettre `InferencePort` avant un mixin.** Le port porte des
   implémentations concrètes — la plupart lèvent `InferenceNotImplemented\
Error`, `agenerate` fait un pont threadé. Aucune n'est abstraite, donc la
   classe se construit sans broncher et le mixin devient du code mort.
   C'est ce qui rendait `generate_sprite` inopérant sur la chaîne de repli.

2. **Deux mixins portant le même nom.** Le premier dans l'ordre des bases
   gagne, le second est ignoré — sans erreur, sans avertissement.

Ces gardes comparent les FONCTIONS, jamais `hasattr` : `hasattr` reste vrai
dans les deux fautes, il ne mesure rien.

La liste des classes est explicite (les découvrir importerait tout le paquet,
donc torch, diffusers et le reste) ; les mixins de chacune, eux, sont lus dans
son MRO — ajouter un mixin à une classe déjà listée est donc couvert sans
toucher à ce fichier.
"""

import inspect

import pytest
from core.ports.inference_port import InferencePort


def _composed_adapters():
    from adapters.inference.brain_api_adapter import BrainAPIAdapter
    from adapters.inference.fallback_adapter import FallbackInferenceAdapter
    from adapters.inference.google_genai_adapter import GoogleGenAIAdapter
    from adapters.inference.unified_inference_adapter import UnifiedInferenceAdapter

    return [
        FallbackInferenceAdapter,
        BrainAPIAdapter,
        GoogleGenAIAdapter,
        UnifiedInferenceAdapter,
    ]


def _mixins_of(cls):
    """Les bases de `cls` qui sont des mixins, dans l'ordre du MRO."""
    return [
        base
        for base in cls.__mro__[1:]
        if base.__name__.endswith("Mixin") and base is not object
    ]


def _public_methods(cls):
    return {
        name
        for name, _ in inspect.getmembers(cls, predicate=inspect.isfunction)
        if not name.startswith("_")
    }


def _own_public_methods(cls):
    """Ce que la classe déclare ELLE-MÊME, sans ce qu'elle hérite."""
    return {
        name
        for name, value in vars(cls).items()
        if not name.startswith("_") and inspect.isfunction(value)
    }


@pytest.mark.parametrize("cls", _composed_adapters(), ids=lambda c: c.__name__)
def test_every_mixin_wins_over_the_port(cls):
    """Faute n° 1 : `InferencePort` placé avant un mixin le rendrait inerte."""
    mixins = _mixins_of(cls)
    assert mixins, f"{cls.__name__} n'est plus composée de mixins"

    for mixin in mixins:
        for name in _own_public_methods(mixin):
            if name in vars(cls):
                continue  # la classe la reprend à son compte : c'est son droit
            servie = getattr(cls, name)
            assert servie is not getattr(
                InferencePort, name, None
            ), f"{cls.__name__}: '{name}' est servie par le port, pas par {mixin.__name__}"
            assert servie is getattr(
                mixin, name
            ), f"{cls.__name__}: '{name}' n'est plus servie par {mixin.__name__}"


@pytest.mark.parametrize("cls", _composed_adapters(), ids=lambda c: c.__name__)
def test_no_two_mixins_claim_the_same_method(cls):
    """Faute n° 2 : un nom porté par deux mixins en tue un silencieusement."""
    vus: dict[str, str] = {}
    collisions = []

    for mixin in _mixins_of(cls):
        for name in _own_public_methods(mixin):
            if name in vus:
                collisions.append(f"{name} ({vus[name]} vs {mixin.__name__})")
            else:
                vus[name] = mixin.__name__

    assert collisions == []


def test_the_guard_reads_something():
    """Un garde qui ne trouverait aucun mixin passerait sur du vide.

    `_own_public_methods` lit `vars()` et non `getmembers` : sans ça, chaque
    mixin exposerait aussi tout ce que ses propres bases lui donnent, et la
    recherche de collisions crierait sur des héritages parfaitement légitimes.
    """
    total = sum(
        len(_own_public_methods(m)) for c in _composed_adapters() for m in _mixins_of(c)
    )
    assert total > 50, f"seulement {total} méthodes lues sur les mixins du paquet"
