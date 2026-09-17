"""`push_hf_model_to_bucket.py` publie le CONTENU des fichiers du snapshot sous
le chemin que le pipeline attend : le cache HF local n'a que des liens vers
`blobs/`, et gcsfuse n'a pas de liens symboliques."""

import importlib.util
import os
from pathlib import Path

import pytest

SCRIPT = (
    Path(__file__).resolve().parents[2]
    / "scripts"
    / "deploy"
    / "gcp"
    / "push_hf_model_to_bucket.py"
)


def _load():
    spec = importlib.util.spec_from_file_location("push_hf", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_snapshot_files_publishes_nested_paths_with_resolved_content(tmp_path):
    mod = _load()
    snap = tmp_path / "snapshots" / "abc"
    (snap / "transformer").mkdir(parents=True)
    (snap / "model_index.json").write_text("{}")
    blob = tmp_path / "blobs" / "deadbeef"
    blob.parent.mkdir()
    blob.write_bytes(b"weights")
    link = snap / "transformer" / "shard.safetensors"
    try:
        os.symlink(blob, link)
    except (OSError, NotImplementedError):
        pytest.skip("liens symboliques indisponibles sur ce poste")

    files = dict(mod.snapshot_files(snap))

    assert set(files) == {"model_index.json", "transformer/shard.safetensors"}
    assert files["transformer/shard.safetensors"] == blob.resolve()
    assert files["transformer/shard.safetensors"].read_bytes() == b"weights"


def test_snapshot_files_uses_posix_separators(tmp_path):
    mod = _load()
    snap = tmp_path / "s"
    (snap / "text_encoder_2").mkdir(parents=True)
    (snap / "text_encoder_2" / "config.json").write_text("{}")
    assert [rel for rel, _ in mod.snapshot_files(snap)] == [
        "text_encoder_2/config.json"
    ]
