# tests/adapters/test_fallback_capability_delegation.py
import inspect

import pytest
from adapters.inference.capability_registry import CapabilityRegistry
from adapters.inference.fallback_adapter import FallbackInferenceAdapter
from core.domain.exceptions import InferenceError
from core.ports.inference_port import InferencePort


class _Base(InferencePort):
    def generate(self, *a, **k):
        return None

    def stream_generate(self, *a, **k):
        yield None

    def get_text_embedding(self, *a, **k):
        return []

    def health_check(self):
        return {"status": "offline"}


class _A(_Base):
    pass


class _B(_Base):
    pass


class _VisionCapable(_Base):
    """Ce que porte réellement `UnifiedInferenceAdapter` via ses deux mixins."""

    def get_text_embedding_clip(self, text, model_id):
        return [0.2] * 512

    def get_character_embedding(self, image_data):
        return [0.3] * 768


def test_adapter_exposes_capability_registry():
    fb = FallbackInferenceAdapter([_A(), _B()])
    assert isinstance(fb._capabilities, CapabilityRegistry)
    assert not hasattr(fb, "_capability_cache")
    assert not hasattr(fb, "_build_capability_cache")
    assert not hasattr(fb, "_is_method_overridden")


def test_generate_capability_routed_via_registry():
    a, b = _A(), _B()
    fb = FallbackInferenceAdapter([a, b])
    capable = fb._capabilities.for_method("generate")
    assert a in capable and b in capable


def test_set_primary_adapter_rebuilds_capabilities():
    a, b = _A(), _B()
    fb = FallbackInferenceAdapter([a, b])
    assert fb._capabilities.for_method("generate") == [a, b]
    assert fb.set_primary_adapter(1) is True
    assert fb._capabilities.for_method("generate") == [b, a]


# --------------------------------------------------------------------------
# Les deux tours de la recherche visuelle.
#
# Le FallbackInferenceAdapter délègue une liste EXPLICITE de méthodes : il n'a
# pas de `__getattr__` fourre-tout. Une méthode absente de cette liste n'est pas
# "transmise quand même" — elle n'existe tout simplement pas sur le moteur que le
# conteneur injecte, et l'appelant se prend un AttributeError en production.
# --------------------------------------------------------------------------


def test_the_clip_text_tower_is_delegated_to_an_adapter_that_has_it():
    vision = _VisionCapable()
    fb = FallbackInferenceAdapter([_A(), vision])

    assert (
        fb.get_text_embedding_clip("une fille aux cheveux blancs", "m") == [0.2] * 512
    )


def test_the_character_encoder_is_delegated_to_an_adapter_that_has_it():
    vision = _VisionCapable()
    fb = FallbackInferenceAdapter([_A(), vision])

    assert fb.get_character_embedding(b"png") == [0.3] * 768


def test_a_chain_that_cannot_serve_clip_text_raises_instead_of_returning_empty():
    """Dans le conteneur web, la chaîne est [BrainAPI, Gemini] : ni l'un ni l'autre
    ne porte CLIP. Rendre `[]` ici, c'est chercher avec un vecteur vide — un
    résultat qui a l'air d'en être un."""
    fb = FallbackInferenceAdapter([_A(), _B()])

    with pytest.raises(InferenceError):
        fb.get_text_embedding_clip("texte", "m")


def test_a_chain_that_cannot_serve_ccip_raises_instead_of_returning_empty():
    fb = FallbackInferenceAdapter([_A(), _B()])

    with pytest.raises(InferenceError):
        fb.get_character_embedding(b"png")


def test_an_adapter_that_crashes_falls_through_to_one_that_works():
    class _Broken(_Base):
        def get_character_embedding(self, image_data):
            raise RuntimeError("le GPU est parti")

    fb = FallbackInferenceAdapter([_Broken(), _VisionCapable()])

    assert fb.get_character_embedding(b"png") == [0.3] * 768


def _public_methods(cls):
    return {
        name
        for name, _ in inspect.getmembers(cls, predicate=inspect.isfunction)
        if not name.startswith("_")
    }


def test_the_mixins_win_the_mro():
    """Le découpage tient par l'ORDRE des bases, pas par leur présence.

    `class Fallback(Texte, Délégations, InferencePort)` sert les deux mixins ;
    mettre `InferencePort` devant le laisse gagner et rend la classe
    abstraite. Ce garde compare les fonctions elles-mêmes plutôt que de faire
    un `hasattr` : `hasattr` reste vrai dans les deux cas, il ne mesure rien.
    """
    from adapters.inference.fallback_capability_delegation import (
        FallbackCapabilityDelegationMixin,
    )
    from adapters.inference.fallback_text_generation import FallbackTextGenerationMixin

    for mixin in (FallbackCapabilityDelegationMixin, FallbackTextGenerationMixin):
        portees = _public_methods(mixin)
        assert portees, f"{mixin.__name__} ne porte plus aucune méthode"

        for name in portees:
            if FallbackInferenceAdapter.__dict__.get(name) is not None:
                continue  # l'adaptateur la reprend à son compte : c'est son droit
            assert getattr(FallbackInferenceAdapter, name) is getattr(
                mixin, name
            ), f"'{name}' n'est plus servie par {mixin.__name__}"


def test_the_two_mixins_do_not_overlap():
    """Deux mixins qui porteraient le MÊME nom se résoudraient en silence par
    l'ordre des bases : le second deviendrait du code mort, sans erreur ni
    avertissement. C'est le risque propre à la composition, et il grandit à
    chaque découpage suivant."""
    from adapters.inference.fallback_capability_delegation import (
        FallbackCapabilityDelegationMixin,
    )
    from adapters.inference.fallback_text_generation import FallbackTextGenerationMixin

    commun = _public_methods(FallbackCapabilityDelegationMixin) & _public_methods(
        FallbackTextGenerationMixin
    )
    assert commun == set()


def test_the_whole_port_surface_is_still_served():
    """Aucune capacité ne se perd : pour chaque méthode publique
    d'`InferencePort`, la chaîne en sert une AUTRE que celle du port — c'est
    exactement le test qu'applique `CapabilityRegistry`.

    Une seule méthode hérite délibérément du port, et la liste est épinglée
    plutôt que devinée : `agenerate`, dont le défaut du port est un pont
    threadé vers `self.generate` — donc vers le `generate` de la chaîne, repli
    compris. L'hériter EST le bon comportement.

    `generate_sprite` figurait ici jusqu'à ce que ce garde le révèle : le port
    lève, rien ne le déléguait, et `VisualNovelService.generate_scene_assets`
    l'appelle sur cette chaîne. Il est délégué depuis.
    """
    port_methods = [
        name
        for name, _ in inspect.getmembers(InferencePort, predicate=inspect.isfunction)
        if not name.startswith("_")
    ]

    non_servies = sorted(
        name
        for name in port_methods
        if getattr(FallbackInferenceAdapter, name) is getattr(InferencePort, name)
    )
    assert non_servies == ["agenerate"]


class _SpriteCapable(_Base):
    """Ce que portent réellement `brain_api`, `unified` et `ImageGenMixin` :
    une mise en forme du prompt qui leur est PROPRE, puis leur `generate_image`.
    C'est la raison pour laquelle la chaîne délègue au lieu de fabriquer le
    prompt elle-même."""

    def generate_sprite(self, prompt, style=""):
        return f"https://sprites/{prompt}"


def test_the_sprite_is_delegated_to_an_adapter_that_has_it():
    """`VisualNovelService.generate_scene_assets` appelle `generate_sprite` sur
    `llm_service.vision_engine` — et faute de `vision_engine` câblé dans le
    conteneur, c'est CETTE chaîne. Sans délégation, elle héritait le défaut du
    port, qui lève : la génération de sprites était morte quel que soit
    l'adaptateur en tête."""
    fb = FallbackInferenceAdapter([_A(), _SpriteCapable()])

    assert fb.generate_sprite("un chevalier") == "https://sprites/un chevalier"


def test_a_chain_that_cannot_serve_a_sprite_raises_instead_of_returning_none():
    """Une URL de sprite vide n'est utilisable par aucun consommateur : c'est
    pourquoi la méthode entre dans `EMPTY_IS_FAILURE`. Sans cette déclaration,
    l'épuisement de la chaîne rendrait `None` en silence — un « asset généré »
    que l'appelant écrirait tel quel dans la scène."""
    fb = FallbackInferenceAdapter([_A(), _B()])

    with pytest.raises(InferenceError):
        fb.generate_sprite("un chevalier")


# --------------------------------------------------------------------------
# `capable_of` : lecture STATIQUE du registre, pour `labs/availability/`.
#
# Contrairement aux méthodes déléguées ci-dessus, `capable_of` ne fait AUCUN
# appel réseau ni chargement de modèle — elle ne fait que consulter
# `CapabilityRegistry.for_method`, déjà construit à l'instanciation de la
# chaîne. C'est ce qui permet à la vue de labo de répondre sans réveiller de
# GPU.
# --------------------------------------------------------------------------


class _VoiceCapable(_Base):
    """Ce que porte réellement un adaptateur TTS de clonage vocal."""

    def clone_voice(self, text, reference_audio, language="fr"):
        return b"wav"


def test_capable_of_is_true_when_an_adapter_overrides_the_method():
    fb = FallbackInferenceAdapter([_A(), _VoiceCapable()])

    assert fb.capable_of("clone_voice") is True


def test_capable_of_is_false_when_no_adapter_overrides_the_method():
    fb = FallbackInferenceAdapter([_A(), _VoiceCapable()])

    assert fb.capable_of("speech_to_speech") is False
