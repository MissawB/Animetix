"""Pose un modèle Hugging Face sur le bucket des modèles, au format du cache
que le brain lit par gcsfuse.

POURQUOI CE SCRIPT. Sur Cloud Run, `HF_HOME` du brain pointe sur le montage
gcsfuse du bucket `animetix-models` (le système de fichiers du conteneur est
en mémoire). gcsfuse sait LIRE ce cache, mais pas y ÉCRIRE des shards de
plusieurs Go : le téléchargement depuis le conteneur échoue (« FlushFile:
input/output error … chunk upload failed after 8 attempts », mesuré le
2026-09-17 sur FLUX.1-schnell) et laisse des `.incomplete` de 34 Go. Tout
modèle lourd se pose donc depuis le poste : téléchargement local dans le
cache HF, puis envoi fichier par fichier sous `snapshots/<sha>/…` (des copies,
pas des liens : gcsfuse n'a pas de liens symboliques) et `refs/main`.

Usage (jeton HF dans `HF_TOKEN`, gcloud authentifié) :

    python scripts/deploy/gcp/push_hf_model_to_bucket.py \\
        black-forest-labs/FLUX.1-schnell --revision 741f7c3c… \\
        --allow "model_index.json" --allow "transformer/*" …

Sans `--allow`, tout le dépôt part (FLUX embarque un checkpoint monolithique
de 23 Go dont diffusers n'a pas besoin : le restreindre est la règle).
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
from pathlib import Path

BUCKET_HUB = "gs://animetix-models/huggingface/hub"


def snapshot_files(snapshot_dir: Path) -> list[tuple[str, Path]]:
    """(chemin relatif publié, fichier réel) pour chaque fichier du snapshot.

    Le cache HF local pointe ses fichiers vers `blobs/` par liens symboliques :
    on publie le CONTENU (résolu), sous le nom que le pipeline attend.
    """
    files: list[tuple[str, Path]] = []
    for path in sorted(snapshot_dir.rglob("*")):
        if path.is_file() or path.is_symlink():
            files.append((path.relative_to(snapshot_dir).as_posix(), path.resolve()))
    return files


def _gcloud_cp(src: Path, dst: str, attempts: int = 5) -> None:
    for attempt in range(1, attempts + 1):
        r = subprocess.run(
            ["gcloud", "storage", "cp", str(src), dst],
            capture_output=True,
            text=True,
            shell=(os.name == "nt"),
        )
        if r.returncode == 0:
            return
        print(f"  tentative {attempt} ratée : {r.stderr[-160:].strip()}", flush=True)
        time.sleep(15 * attempt)
    raise SystemExit(f"envoi abandonné : {src}")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("repo_id")
    p.add_argument("--revision", default=None, help="sha de commit (défaut : main)")
    p.add_argument(
        "--allow", action="append", default=[], help="motif à inclure (répétable)"
    )
    p.add_argument("--bucket-hub", default=BUCKET_HUB)
    p.add_argument("--dry-run", action="store_true")
    args = p.parse_args(argv)

    from huggingface_hub import snapshot_download

    snapshot_dir = Path(
        snapshot_download(
            args.repo_id,
            revision=args.revision,
            allow_patterns=args.allow or None,
            max_workers=4,
        )
    )
    sha = snapshot_dir.name
    repo_dir = f"{args.bucket_hub}/models--{args.repo_id.replace('/', '--')}"
    files = snapshot_files(snapshot_dir)
    total = sum(real.stat().st_size for _, real in files)
    print(f"{len(files)} fichiers, {total / 1e9:.1f} Go, snapshot {sha}")
    if args.dry_run:
        for rel, _ in files:
            print("  ", rel)
        return 0
    t0 = time.time()
    for rel, real in sorted(files, key=lambda f: f[1].stat().st_size):
        _gcloud_cp(real, f"{repo_dir}/snapshots/{sha}/{rel}")
        print(f"{time.time() - t0:6.0f}s  {rel}", flush=True)
    ref = Path(os.environ.get("TMP", "/tmp")) / "hf_ref_main"
    ref.write_text(sha, encoding="ascii")
    _gcloud_cp(ref, f"{repo_dir}/refs/main")
    print(f"refs/main = {sha} ; terminé en {time.time() - t0:.0f} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
