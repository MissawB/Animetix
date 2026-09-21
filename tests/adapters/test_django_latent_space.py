"""Le chemin « base » de l'espace latent : `sync_latent_space` écrit,
`load_latent_space` rend ce que la page attend.

`LatentSpacePage` lit `x`, `y`, `z`, `title`/`name`, `cluster`, `image`,
`category`, `year` au premier niveau de chaque point. Le lecteur rangeait
`image`/`year`/`category` sous `metadata`, invisibles pour la page — un espace
écrit mais affiché sans images ni couleurs.
"""

import pytest
from adapters.persistence.django_repository_adapter import DjangoRepositoryAdapter


@pytest.mark.django_db
def test_sync_then_load_round_trips_the_points_with_display_fields_on_top():
    adapter = DjangoRepositoryAdapter()
    written = adapter.sync_latent_space(
        "Anime",
        "Thematic",
        [
            {
                "external_id": "anime:1",
                "title": "Monster",
                "x": 1.0,
                "y": 2.0,
                "z": 3.0,
                "cluster": 4,
                "metadata": {
                    "image": "/m.png",
                    "year": "2004",
                    "category": "Anime",
                    "name": "Monster",
                    "description": "Un chirurgien sauve un enfant.",
                },
            }
        ],
    )
    assert written == 1

    points = adapter.load_latent_space("anime", "thematic")

    assert points is not None and len(points) == 1
    p = points[0]
    assert (p["x"], p["y"], p["z"], p["cluster"]) == (1.0, 2.0, 3.0, 4)
    assert p["title"] == "Monster" and p["external_id"] == "anime:1"
    # ce que la page lit au premier niveau
    assert p["image"] == "/m.png"
    assert p["year"] == "2004"
    assert p["category"] == "Anime"
    assert p["name"] == "Monster"
    assert p["description"] == "Un chirurgien sauve un enfant."
    assert p["metadata"]["image"] == "/m.png"  # conservé pour les autres lecteurs


@pytest.mark.django_db
def test_sync_replaces_the_space_instead_of_appending():
    adapter = DjangoRepositoryAdapter()
    base = {"x": 0.0, "y": 0.0, "z": 0.0, "cluster": 0, "metadata": {}}
    adapter.sync_latent_space(
        "manga", "visual", [{"external_id": "a", "title": "A", **base}]
    )
    adapter.sync_latent_space(
        "manga",
        "visual",
        [
            {"external_id": "b", "title": "B", **base},
            {"external_id": "c", "title": "C", **base},
        ],
    )
    points = adapter.load_latent_space("manga", "visual")
    assert sorted(p["external_id"] for p in points) == ["b", "c"]


@pytest.mark.django_db
def test_an_unwritten_space_reads_as_none_so_the_json_fallback_can_run():
    adapter = DjangoRepositoryAdapter()
    assert adapter.load_latent_space("character", "visual") is None
