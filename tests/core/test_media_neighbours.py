"""Les voisins d'une œuvre dans l'espace vectoriel d'Animetix.

C'est la seule donnée de la fiche qui n'existe nulle part ailleurs (spec
`docs/specs/2026-09-24-adsense-fiches-enrichies-design.md`, étape B) : elle est
calculée une fois par une commande, jamais à la requête (~800 ms par requête
pgvector mesurés en prod le 2026-09-24).
"""

import numpy as np
import pytest
from core.domain.services.media_neighbours import nearest_neighbours


def test_each_item_gets_its_closest_items_by_cosine_never_itself():
    ids = ["a", "b", "c", "d"]
    vectors = [[1, 0], [0.9, 0.1], [0, 1], [0.1, 0.9]]

    result = nearest_neighbours(ids, vectors, k=1)

    assert result == {"a": ["b"], "b": ["a"], "c": ["d"], "d": ["c"]}


def test_the_scale_of_a_vector_does_not_matter():
    ids = ["a", "b", "c"]
    vectors = [[10, 0], [0.5, 0.01], [0, 3]]

    assert nearest_neighbours(ids, vectors, k=1)["a"] == ["b"]


def test_k_is_capped_by_the_number_of_other_items():
    result = nearest_neighbours(["a", "b"], [[1, 0], [0, 1]], k=6)

    assert result == {"a": ["b"], "b": ["a"]}


def test_neighbours_are_ordered_from_closest_to_farthest():
    ids = ["q", "near", "mid", "far"]
    vectors = [[1, 0], [0.99, 0.14], [0.7, 0.7], [0, 1]]

    assert nearest_neighbours(ids, vectors, k=3)["q"] == ["near", "mid", "far"]


def test_a_duplicate_id_is_refused():
    with pytest.raises(ValueError):
        nearest_neighbours(["a", "a"], np.eye(2), k=1)
