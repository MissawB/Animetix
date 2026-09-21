"""L'espace latent : une projection 3D des vecteurs, écrite en base.

État de prod mesuré le 2026-09-20 : le tableau de bord `/lab/latent/` était
vide par ses deux chemins — la table `LatentSpacePoint` n'avait jamais été
écrite (`sync_latent_space` n'avait aucun appelant) et les artefacts JSON de
`pipeline/mlops/latent_space_viz.py` vivaient dans le job mlops en pause,
sans destination sur le bucket. Ce module est la moitié pure : la table des
espaces servis et la projection ; la commande `build_latent_space` l'écrit
via `sync_latent_space`, le chemin que le lecteur consulte en premier.
"""

import numpy as np
import pytest
from core.domain.services.latent_space import (
    LATENT_SPACES,
    LatentSpace,
    project_points,
)


def test_the_served_spaces_cover_what_the_page_offers():
    """La page propose anime / manga / personnages × thématique / visuel.
    « Scénario » n'a aucune collection : il n'est pas promis ici."""
    keys = {(s.media_type, s.vibe_type) for s in LATENT_SPACES}
    assert keys == {
        ("anime", "thematic"),
        ("manga", "thematic"),
        ("character", "thematic"),
        ("anime", "visual"),
        ("manga", "visual"),
        ("character", "visual"),
    }
    for space in LATENT_SPACES:
        assert isinstance(space, LatentSpace)
        assert space.collection


def test_visual_spaces_filter_the_shared_clip_collection_by_media_type():
    by_key = {(s.media_type, s.vibe_type): s for s in LATENT_SPACES}
    assert by_key[("anime", "visual")].collection == "unified_clip_space"
    assert by_key[("anime", "visual")].where == {"media_type": "Anime"}
    assert by_key[("manga", "visual")].where == {"media_type": "Manga"}
    assert by_key[("character", "visual")].collection == "character_ccip_space"
    assert by_key[("anime", "thematic")].where is None


def _cloud(n, dim, seed):
    rng = np.random.default_rng(seed)
    # deux nuages bien séparés, pour que les groupes aient un sens
    a = rng.normal(0.0, 0.05, size=(n // 2, dim)) + np.eye(dim)[0]
    b = rng.normal(0.0, 0.05, size=(n - n // 2, dim)) + np.eye(dim)[1]
    return np.vstack([a, b])


def test_project_points_gives_each_vector_coordinates_a_cluster_and_its_identity():
    emb = _cloud(40, 16, seed=1)
    metas = [
        {
            "title": f"T{i}",
            "external_id": f"x:{i}",
            "image_url": f"/i{i}.png",
            "release_year": 2000 + i,
            "media_type": "Anime",
        }
        for i in range(40)
    ]

    points = project_points(emb, metas, n_clusters=2, seed=7)

    assert len(points) == 40
    p = points[0]
    assert {"external_id", "title", "x", "y", "z", "cluster", "metadata"} <= set(p)
    assert p["external_id"] == "x:0" and p["title"] == "T0"
    assert all(isinstance(q[k], float) for q in points for k in ("x", "y", "z"))
    assert set(q["cluster"] for q in points) == {0, 1}
    # les deux nuages ne se mélangent pas dans les groupes
    first_half = {q["cluster"] for q in points[:20]}
    second_half = {q["cluster"] for q in points[20:]}
    assert first_half != second_half and len(first_half) == len(second_half) == 1
    assert p["metadata"] == {
        "image": "/i0.png",
        "year": "2000",
        "category": "Anime",
        "name": "T0",
        "description": "",
    }


def test_project_points_is_deterministic_for_a_seed():
    emb = _cloud(30, 8, seed=3)
    metas = [{"title": str(i), "external_id": str(i)} for i in range(30)]
    a = project_points(emb, metas, n_clusters=2, seed=11)
    b = project_points(emb, metas, n_clusters=2, seed=11)
    assert [(p["x"], p["y"], p["z"]) for p in a] == [
        (p["x"], p["y"], p["z"]) for p in b
    ]


def test_too_few_points_is_refused_rather_than_projected_into_noise():
    emb = _cloud(4, 8, seed=5)
    metas = [{"title": str(i), "external_id": str(i)} for i in range(4)]
    with pytest.raises(ValueError):
        project_points(emb, metas, n_clusters=2, seed=1)


def test_project_points_carries_a_synopsis_excerpt_from_the_embedded_document():
    """Le texte embarqué d'une collection thématique EST le synopsis ; la page
    l'affiche sous la fiche. Tronqué à SYNOPSIS_CHARS : un point n'est pas une
    fiche. Sans document (espaces visuels), on tente `description` des
    métadonnées, sinon vide."""
    from core.domain.services.latent_space import SYNOPSIS_CHARS

    emb = _cloud(10, 8, seed=2)
    metas = [{"title": str(i), "external_id": str(i)} for i in range(10)]
    metas[1]["description"] = "Depuis les métadonnées."
    docs = ["Un chirurgien sauve un enfant. " * 40] + [""] * 9

    points = project_points(emb, metas, n_clusters=2, seed=1, documents=docs)

    assert points[0]["metadata"]["description"].startswith("Un chirurgien sauve")
    assert len(points[0]["metadata"]["description"]) <= SYNOPSIS_CHARS
    assert points[1]["metadata"]["description"] == "Depuis les métadonnées."
    assert points[2]["metadata"]["description"] == ""
