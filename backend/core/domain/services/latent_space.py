"""L'espace latent servi par `/lab/latent/` : quels vecteurs, projetés comment.

Mesuré en prod le 2026-09-20 : le tableau de bord était vide par ses deux
chemins. La table `LatentSpacePoint` n'avait jamais été écrite — son seul
écrivain, `sync_latent_space`, n'avait aucun appelant — et les artefacts JSON
de `pipeline/mlops/latent_space_viz.py` naissaient dans le job mlops en pause,
sans destination sur le bucket, donc jamais dans l'image servie.

Ce module est la moitié pure : la table des espaces (quelle collection
pgvector, quel filtre) et la projection. La commande `build_latent_space`
lit les vecteurs, projette, et écrit par `sync_latent_space` — le chemin que
`load_latent_space` consulte en premier, sans rebuild d'image.

Projection : t-SNE en trois dimensions sur des vecteurs normalisés (le même
choix que l'ancien pipeline, qui avait été mesuré lisible), puis des groupes
k-means pour la couleur — le lecteur colore par `category` ou `cluster`.
"""

from dataclasses import dataclass
from typing import Any, Dict, List, Mapping, Optional, Sequence

import numpy as np

MIN_POINTS = 5
# Un point n'est pas une fiche : le synopsis affiché sous le point est un extrait.
SYNOPSIS_CHARS = 400


@dataclass(frozen=True)
class LatentSpace:
    media_type: str  # ce que la page envoie : anime / manga / character
    vibe_type: str  # thematic / visual
    collection: str  # collection pgvector
    where: Optional[Mapping[str, Any]] = None  # filtre de métadonnées


LATENT_SPACES: Sequence[LatentSpace] = (
    # Texte : les collections de `TEXT_COLLECTIONS`, une par type.
    LatentSpace("anime", "thematic", "anime_thematic"),
    LatentSpace("manga", "thematic", "manga_thematic"),
    LatentSpace("character", "thematic", "character_vibe"),
    # Image : CLIP sur les jaquettes (une collection pour anime ET manga,
    # `media_type` en métadonnée), CCIP sur les personnages.
    LatentSpace("anime", "visual", "unified_clip_space", {"media_type": "Anime"}),
    LatentSpace("manga", "visual", "unified_clip_space", {"media_type": "Manga"}),
    LatentSpace("character", "visual", "character_ccip_space"),
)


def _excerpt(text: Optional[str]) -> str:
    text = " ".join(str(text or "").split())
    if len(text) <= SYNOPSIS_CHARS:
        return text
    cut = text[:SYNOPSIS_CHARS].rsplit(" ", 1)[0]
    return cut + "…"


def _point_metadata(meta: Mapping[str, Any], document: Optional[str]) -> Dict[str, Any]:
    """Ce que la page affiche : image, année, catégorie, nom, synopsis. Les
    clés des vecteurs (`image_url`, `release_year`, `media_type`) sont
    traduites ici, une fois, plutôt que dans le lecteur. Le synopsis vient du
    texte embarqué (les collections thématiques embarquent la description) ;
    sans document, de `description` en métadonnée ; sinon vide."""
    title = meta.get("title") or meta.get("name") or ""
    year = meta.get("year") or meta.get("release_year")
    return {
        "image": meta.get("image") or meta.get("image_url") or "",
        "year": str(year) if year not in (None, "") else "",
        "category": meta.get("category") or meta.get("media_type") or "",
        "name": title,
        "description": _excerpt(document or meta.get("description")),
    }


def project_points(
    embeddings: Sequence[Sequence[float]],
    metadatas: Sequence[Mapping[str, Any]],
    *,
    n_clusters: int = 12,
    seed: int = 42,
    documents: Optional[Sequence[Optional[str]]] = None,
) -> List[Dict[str, Any]]:
    """Projette `embeddings` en 3D et rend une ligne par vecteur, prête pour
    `sync_latent_space`. Refuse moins de `MIN_POINTS` vecteurs : t-SNE y
    rend du bruit, pas une carte."""
    from sklearn.cluster import KMeans
    from sklearn.manifold import TSNE

    matrix = np.asarray(embeddings, dtype=np.float32)
    if matrix.ndim != 2 or matrix.shape[0] < MIN_POINTS:
        raise ValueError(
            f"{matrix.shape[0] if matrix.ndim == 2 else 0} vecteurs : "
            f"il en faut au moins {MIN_POINTS} pour projeter"
        )
    if len(metadatas) != matrix.shape[0]:
        raise ValueError("autant de métadonnées que de vecteurs, pas moins")
    if documents is not None and len(documents) != matrix.shape[0]:
        raise ValueError("autant de documents que de vecteurs, pas moins")

    norms = np.linalg.norm(matrix, axis=1, keepdims=True)
    matrix = matrix / (norms + 1e-9)

    n = matrix.shape[0]
    coords = TSNE(
        n_components=3,
        perplexity=min(30, n - 1),
        init="pca",
        learning_rate="auto",
        random_state=seed,
    ).fit_transform(matrix)

    k = max(1, min(n_clusters, n))
    labels = KMeans(n_clusters=k, n_init=10, random_state=seed).fit_predict(matrix)

    points: List[Dict[str, Any]] = []
    for i, meta in enumerate(metadatas):
        title = meta.get("title") or meta.get("name") or ""
        points.append(
            {
                "external_id": str(meta.get("external_id") or meta.get("id") or i),
                "title": title,
                "x": float(coords[i][0]),
                "y": float(coords[i][1]),
                "z": float(coords[i][2]),
                "cluster": int(labels[i]),
                "metadata": _point_metadata(
                    meta, documents[i] if documents is not None else None
                ),
            }
        )
    return points
