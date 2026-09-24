"""Les œuvres les plus proches d'une œuvre, selon l'espace vectoriel d'Animetix.

Seule donnée d'une fiche qui n'existe nulle part ailleurs : les synopsis viennent
d'AniList, les voisins viennent de NOS vecteurs (`anime_thematic`,
`manga_thematic`). Réponse au refus AdSense du 2026-09-24 (« contenu à faible
valeur »), spec `docs/specs/2026-09-24-adsense-fiches-enrichies-design.md`.

Calculés une fois par `build_media_neighbours`, jamais à la requête : une
requête pgvector coûtait ~800 ms en prod. Ici, une collection entière (4 537
mangas au plus) tient en mémoire ; le produit de la matrice normalisée par
elle-même donne toutes les similarités cosinus d'un coup.
"""

from typing import Dict, List, Sequence

import numpy as np

NEIGHBOURS = 6


def nearest_neighbours(
    ids: Sequence[str], vectors, *, k: int = NEIGHBOURS
) -> Dict[str, List[str]]:
    """Pour chaque identifiant, ses `k` voisins du plus proche au plus lointain,
    jamais lui-même."""
    if len(set(ids)) != len(ids):
        raise ValueError("identifiants en double : un voisin serait ambigu")
    matrix = np.asarray(vectors, dtype=np.float32)
    if matrix.shape[0] != len(ids):
        raise ValueError("autant de vecteurs que d'identifiants")
    matrix = matrix / (np.linalg.norm(matrix, axis=1, keepdims=True) + 1e-9)
    similarity = matrix @ matrix.T
    np.fill_diagonal(similarity, -np.inf)

    k = max(0, min(k, len(ids) - 1))
    result: Dict[str, List[str]] = {}
    for row, item_id in enumerate(ids):
        if k == 0:
            result[item_id] = []
            continue
        top = np.argpartition(-similarity[row], k - 1)[:k]
        top = top[np.argsort(-similarity[row][top])]
        result[item_id] = [ids[j] for j in top]
    return result
