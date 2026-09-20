"""`build_latent_space` : lit chaque espace, projette, écrit par `sync_latent_space`."""

from unittest.mock import MagicMock, patch

import numpy as np
import pytest
from django.core.management import call_command

CMD = "animetix.management.commands.build_latent_space"


def _collection(n, dim=8, media_type="Anime"):
    rng = np.random.default_rng(n)
    coll = MagicMock()
    coll.get.return_value = {
        "ids": [str(i) for i in range(n)],
        "embeddings": rng.normal(size=(n, dim)).tolist(),
        "metadatas": [
            {
                "title": f"T{i}",
                "external_id": f"{media_type.lower()}:{i}",
                "media_type": media_type,
                "image_url": f"/{i}.png",
                "release_year": 1990 + i,
            }
            for i in range(n)
        ],
    }
    return coll


def _run(manager, repository, **opts):
    with (
        patch(f"{CMD}._vector_manager", return_value=manager),
        patch(f"{CMD}._repository", return_value=repository),
    ):
        call_command("build_latent_space", **opts)


@pytest.mark.django_db
def test_the_command_projects_every_space_and_writes_it_through_sync_latent_space():
    manager = MagicMock()
    manager.get_collection.side_effect = lambda name: _collection(12)
    repository = MagicMock()
    repository.sync_latent_space.return_value = 12

    _run(manager, repository)

    written = {
        (c.args[0], c.args[1]): c.args[2]
        for c in repository.sync_latent_space.call_args_list
    }
    assert set(written) == {
        ("anime", "thematic"),
        ("manga", "thematic"),
        ("character", "thematic"),
        ("anime", "visual"),
        ("manga", "visual"),
        ("character", "visual"),
    }
    sample = written[("anime", "thematic")]
    assert len(sample) == 12
    assert {"external_id", "title", "x", "y", "z", "cluster", "metadata"} <= set(
        sample[0]
    )
    names = [c.args[0] for c in manager.get_collection.call_args_list]
    assert "unified_clip_space" in names and "character_ccip_space" in names


@pytest.mark.django_db
def test_the_shared_clip_collection_is_read_with_its_media_filter():
    seen = {}

    def _by_name(name):
        coll = _collection(10)
        seen[name] = coll
        return coll

    manager = MagicMock()
    manager.get_collection.side_effect = _by_name
    repository = MagicMock()
    repository.sync_latent_space.return_value = 10

    _run(manager, repository, media="manga", vibe="visual")

    assert list(seen) == ["unified_clip_space"]
    assert seen["unified_clip_space"].get.call_args.kwargs["where"] == {
        "media_type": "Manga"
    }
    calls = repository.sync_latent_space.call_args_list
    assert [(c.args[0], c.args[1]) for c in calls] == [("manga", "visual")]


@pytest.mark.django_db
def test_a_space_too_small_is_skipped_and_the_others_still_written():
    manager = MagicMock()
    manager.get_collection.side_effect = lambda name: (
        _collection(2) if name == "character_vibe" else _collection(10)
    )
    repository = MagicMock()
    repository.sync_latent_space.return_value = 10

    _run(manager, repository)

    keys = {(c.args[0], c.args[1]) for c in repository.sync_latent_space.call_args_list}
    assert ("character", "thematic") not in keys
    assert len(keys) == 5


@pytest.mark.django_db
def test_an_unreadable_collection_is_skipped_not_fatal():
    manager = MagicMock()

    def _by_name(name):
        if name == "character_ccip_space":
            raise RuntimeError("relation does not exist")
        return _collection(10)

    manager.get_collection.side_effect = _by_name
    repository = MagicMock()
    repository.sync_latent_space.return_value = 10

    _run(manager, repository)

    keys = {(c.args[0], c.args[1]) for c in repository.sync_latent_space.call_args_list}
    assert ("character", "visual") not in keys
    assert len(keys) == 5
