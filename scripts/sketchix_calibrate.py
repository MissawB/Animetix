# scripts/sketchix_calibrate.py
"""Mesure les cosinus qui calibrent le pourcentage de Sketchix, par style.

Usage (depuis la racine du dépôt, venv du projet) :

  python scripts/sketchix_calibrate.py [--style character|poster|manga] \
      --reference ref.png \
      --same alt1.png alt2.png --others a.png b.png c.png d.png e.png \
      [--sketches s1.png s2.png s3.png]

`--style` (défaut `character`) choisit l'encodeur de la cible (`TARGETS` du
service) : CCIP pour les personnages, le CLIP anime de la recherche visuelle
(`ANIME_CLIP_MODEL_ID`) pour les jaquettes et les planches. Même protocole
pour les trois : blanc, gribouillis, 5 autres sujets, 2 « même sujet »,
croquis proxy.

Chaque argument est un chemin local OU une URL http(s). Le script fabrique
lui-même le canvas blanc 512x512 et un gribouillis aléatoire (graine fixe).

Sortie : un tableau markdown (à coller dans la spec v2, section 9 ; v1
section 4.3 pour `character`) et les bornes suggérées : FLOOR =
médiane(gribouillis + autres), CEIL = médiane(same). Ne modifie aucun fichier :
la décision reste humaine — reporter les bornes dans `BOUNDS[style]`.
"""

import argparse
import io
import os
import random
import statistics
import sys
from typing import Callable, List

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))

import httpx  # noqa: E402
from core.domain.services.sketchix_scoring import TARGETS, cosine  # noqa: E402
from core.utils.model_registry import ANIME_CLIP_MODEL_ID  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

SIZE = 512


def load(src: str) -> Image.Image:
    if src.startswith("http://") or src.startswith("https://"):
        r = httpx.get(src, timeout=30, follow_redirects=True)
        r.raise_for_status()
        return Image.open(io.BytesIO(r.content))
    return Image.open(src)


def blank() -> Image.Image:
    return Image.new("RGB", (SIZE, SIZE), "white")


def scribble(seed: int = 7) -> Image.Image:
    rng = random.Random(seed)
    img = blank()
    d = ImageDraw.Draw(img)
    x, y = SIZE // 2, SIZE // 2
    for _ in range(400):
        nx = max(0, min(SIZE, x + rng.randint(-40, 40)))
        ny = max(0, min(SIZE, y + rng.randint(-40, 40)))
        d.line([(x, y), (nx, ny)], fill="black", width=4)
        x, y = nx, ny
    return img


def encoder_for(style: str) -> Callable[[Image.Image], List[float]]:
    """Le même encodeur que le service pour ce style, chargé à la demande
    (les imports tirent torch et téléchargent les poids)."""
    target = TARGETS[style]
    if target.encoder == "ccip":
        from adapters.inference.ccip_vision import _ccip_extract_feature

        return _ccip_extract_feature
    from adapters.inference.clip_vision import _load_open_clip

    model = _load_open_clip(ANIME_CLIP_MODEL_ID)
    return model.encode_image


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--style", choices=sorted(TARGETS), default="character")
    p.add_argument("--reference", required=True)
    p.add_argument("--same", nargs="*", default=[])
    p.add_argument("--others", nargs="*", default=[])
    p.add_argument("--sketches", nargs="*", default=[])
    a = p.parse_args()

    feat = encoder_for(a.style)
    ref = feat(load(a.reference))
    rows = [
        ("canvas blanc", cosine(feat(blank()), ref)),
        ("gribouillis", cosine(feat(scribble()), ref)),
    ]
    fakes = [rows[1][1]]
    for i, src in enumerate(a.others, 1):
        c = cosine(feat(load(src)), ref)
        rows.append((f"autre sujet {i}", c))
        fakes.append(c)
    sames = []
    for i, src in enumerate(a.same, 1):
        c = cosine(feat(load(src)), ref)
        rows.append((f"même sujet, image {i}", c))
        sames.append(c)
    for i, src in enumerate(a.sketches, 1):
        rows.append((f"croquis main {i}", cosine(feat(load(src)), ref)))

    encoder = TARGETS[a.style].encoder.upper()
    print(f"Style `{a.style}` — encodeur {encoder}\n")
    print(f"| Paire (↔ référence, {a.style}) | cosinus {encoder} |")
    print("| --- | --- |")
    for name, c in rows:
        print(f"| {name} | {c:.4f} |")
    floor = statistics.median(fakes)
    print(f"\nFLOOR suggéré (médiane gribouillis + autres) : {floor:.4f}")
    if sames:
        ceil = statistics.median(sames)
        print(f"CEIL suggéré (médiane même sujet) : {ceil:.4f}")
        print(f"Écart CEIL − FLOOR : {ceil - floor:.4f}")
    else:
        print("CEIL : aucune image --same fournie, non mesurable.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
