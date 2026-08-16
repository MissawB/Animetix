"""La propriete qui a clos le chantier « elargir fine: ».

Un trait derive des tags/genres est une FONCTION DETERMINISTE d'attributs deja
presents dans la signature de l'oeuvre. Deux oeuvres qui portaient la meme
signature en recoivent donc exactement les memes traits, et restent
indistinguables : le plafond de reussite -- `signatures distinctes / N` -- ne
peut pas monter d'un iota.

Ce n'est pas une observation empirique qu'un catalogue plus riche pourrait
dementir, c'est une propriete de la derivation. Ces tests l'encodent pour que
personne n'ait a refaire la mesure du 2026-08-16 avant de rouvrir le sujet.

Rapport : docs/analysis/2026-08-16-akinetix-fine-attributes-refutation.md
"""

import pytest

from scripts.benchmark.akinetix_eig.ceiling import win_rate_ceiling
from scripts.benchmark.akinetix_eig.fine_regimes import (
    derive_traits,
    item_signal,
    signatures_for,
)

# Deux oeuvres a signature IDENTIQUE (la collision que le plafond compte), plus
# une troisieme distincte. Les ids sont ceux que `item_attribute_set` lit.
COLLIDING = [
    {"id": 1, "title": "A", "genres": ["Action"], "tags": ["Magic"]},
    {"id": 2, "title": "B", "genres": ["Action"], "tags": ["Magic"]},
    {"id": 3, "title": "C", "genres": ["Comedy"], "tags": ["Sports"]},
]

RULES = {
    "utilise_la_magie": {"magic"},
    "fait_du_sport": {"sports"},
    "part_au_combat": {"action"},
}


# --- Le signal derive -----------------------------------------------------


def test_signal_merges_genres_and_tags_lowercased():
    """La regle matche sur un signal en minuscules, genres et tags confondus."""
    assert item_signal(COLLIDING[0]) == {"action", "magic"}


def test_signal_drops_polluted_tags():
    """Le filtre `is_valid_micro_tag` s'applique : une phrase n'est pas un tag."""
    item = {"id": 9, "genres": [], "tags": ["Magic", "x" * 80]}
    assert item_signal(item) == {"magic"}


def test_derivation_is_a_pure_function_of_the_signal():
    """Meme signal, memes traits -- c'est toute la demonstration."""
    left, right = derive_traits(COLLIDING, RULES), derive_traits(COLLIDING, RULES)
    assert left == right
    assert left["1"] == left["2"]


def test_derivation_skips_items_without_any_trait():
    """Une fiche qu'aucune regle n'attrape n'entre pas dans la table."""
    derived = derive_traits(COLLIDING, {"utilise_la_magie": {"magic"}})
    assert set(derived) == {"1", "2"}


# --- La propriete qui clot le chantier ------------------------------------


def test_derived_traits_never_raise_the_ceiling():
    """Le coeur : une derivation ne separe jamais deux oeuvres confondues."""
    before = signatures_for(COLLIDING, {})
    after = signatures_for(COLLIDING, derive_traits(COLLIDING, RULES))
    assert win_rate_ceiling(after) == win_rate_ceiling(before)
    # 2 signatures pour 3 oeuvres, avant comme apres : A et B restent confondues.
    assert len(set(after)) == len(set(before)) == 2


@pytest.mark.parametrize("width", [1, 5, 25, 100])
def test_the_ceiling_is_insensitive_to_the_number_of_derived_traits(width):
    """Elargir la table ne change rien : 1 regle ou 100, meme plafond.

    C'est le resultat contre-intuitif du 2026-08-16. Le reflexe -- « plus
    d'attributs, plus de pouvoir discriminant » -- est faux des lors que les
    attributs ajoutes sont calcules a partir de ceux qui sont deja la.
    """
    wide = {f"trait_{i}": {"magic", "action", "sports"} for i in range(width)}
    after = signatures_for(COLLIDING, derive_traits(COLLIDING, wide))
    assert win_rate_ceiling(after) == win_rate_ceiling(signatures_for(COLLIDING, {}))


def test_a_non_derived_trait_can_raise_the_ceiling():
    """Le contrepoint, sans lequel le test precedent se lirait mal.

    Ce qui manquait a `fine:` n'etait pas du volume, c'etait de l'information
    EXTERIEURE aux tags -- ce que le pipeline LLM sur les biographies devait
    produire. Un seul trait pose a la main separe ce que cent traits derives
    laissent confondu.
    """
    hand_written = {"1": {"a_des_cheveux_blonds": True}}
    after = signatures_for(COLLIDING, hand_written)
    assert win_rate_ceiling(after) > win_rate_ceiling(signatures_for(COLLIDING, {}))
    assert len(set(after)) == 3
