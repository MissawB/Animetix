"""`build_media_neighbours` : lit une collection thématique, écrit les voisins
de chaque œuvre dans `metadata.neighbours`, sans toucher au reste."""

from unittest.mock import MagicMock, patch

import pytest
from animetix.models import MediaItem
from django.core.management import call_command

CMD = "animetix.management.commands.build_media_neighbours"


def _collection(rows):
    coll = MagicMock()
    coll.get.return_value = {
        "ids": [r[0] for r in rows],
        "embeddings": [r[2] for r in rows],
        "metadatas": [
            {"external_id": r[0], "title": r[1], "media_type": "Anime"} for r in rows
        ],
    }
    return coll


def _run(collections, **opts):
    manager = MagicMock()
    manager.get_collection.side_effect = lambda name: collections.get(
        name, _collection([])
    )
    with patch(f"{CMD}._vector_manager", return_value=manager):
        call_command("build_media_neighbours", **opts)
    return manager


@pytest.mark.django_db
def test_each_work_receives_its_neighbours_with_title_and_type():
    for ext, title in (("1", "Monster"), ("2", "Pluto"), ("3", "K-On!")):
        MediaItem.objects.create(
            external_id=ext, media_type="Anime", title=title, metadata={"genres": ["x"]}
        )
    rows = [
        ("1", "Monster", [1, 0]),
        ("2", "Pluto", [0.9, 0.1]),
        ("3", "K-On!", [0, 1]),
    ]

    _run({"anime_thematic": _collection(rows)}, k=1)

    monster = MediaItem.objects.get(external_id="1", media_type="Anime")
    assert monster.metadata["neighbours"] == [
        {"id": "2", "media_type": "Anime", "title": "Pluto"}
    ]
    assert monster.metadata["genres"] == ["x"]  # le reste de metadata est intact


@pytest.mark.django_db
def test_a_vector_absent_from_the_catalogue_is_left_out_before_ranking():
    """Écarté AVANT le calcul, pas après : la fiche garde ses k voisins réels
    au lieu d'en perdre un par vecteur orphelin."""
    MediaItem.objects.create(external_id="1", media_type="Anime", title="Monster")
    MediaItem.objects.create(external_id="3", media_type="Anime", title="Z")
    rows = [
        ("1", "Monster", [1, 0]),
        ("ghost", "Fantôme", [0.99, 0.01]),
        ("3", "Z", [0, 1]),
    ]

    _run({"anime_thematic": _collection(rows)}, k=1)

    item = MediaItem.objects.get(external_id="1", media_type="Anime")
    assert [n["id"] for n in item.metadata["neighbours"]] == ["3"]


@pytest.mark.django_db
def test_the_connection_is_checked_before_writing():
    MediaItem.objects.create(external_id="1", media_type="Anime", title="A")
    MediaItem.objects.create(external_id="2", media_type="Anime", title="B")
    rows = [("1", "A", [1, 0]), ("2", "B", [0, 1])]
    order = []
    with patch(
        f"{CMD}.close_old_connections", side_effect=lambda: order.append("check")
    ):
        _run({"anime_thematic": _collection(rows)}, k=1)
    assert order, "aucune vérification de connexion avant l'écriture"
