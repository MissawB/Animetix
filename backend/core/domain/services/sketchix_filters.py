"""Sketchix hardcore — déformer l'image sans la rendre indevinable.

Deux à trois filtres tirés au sort par une graine (code du salon + index de
manche) : tous les joueurs voient la même image, et la manche se rejoue à
l'identique. Règles : jamais `edges` + `pixelate` ensemble (illisible) ; au
moins un filtre qui préserve la silhouette. PIL seul, aucune I/O.
"""

import base64
import io
import math
import random
from dataclasses import dataclass
from typing import List

from PIL import Image, ImageFilter, ImageOps

FILTERS = (
    "pixelate",
    "blur",
    "posterize",
    "invert",
    "edges",
    "swirl",
    "tiles",
    "hue_shift",
)
SILHOUETTE = frozenset({"blur", "posterize", "invert", "hue_shift"})
MAX_SIDE = 512
MAX_BYTES = 120_000


@dataclass(frozen=True)
class HardcoreResult:
    image_bytes: bytes
    filters: List[str]
    mime: str = "image/jpeg"


def choose_filters(seed: str) -> List[str]:
    rng = random.Random(seed)
    while True:
        k = rng.choice((2, 3))
        chosen = rng.sample(FILTERS, k)
        if {"edges", "pixelate"} <= set(chosen):
            continue
        if not set(chosen) & SILHOUETTE:
            continue
        return chosen


def _pixelate(img, rng):
    block = rng.randint(12, 28)
    small = img.resize(
        (max(1, img.width // block), max(1, img.height // block)), Image.NEAREST
    )
    return small.resize(img.size, Image.NEAREST)


def _blur(img, rng):
    return img.filter(ImageFilter.GaussianBlur(rng.randint(4, 9)))


def _posterize(img, rng):
    return ImageOps.posterize(img, rng.randint(2, 3))


def _invert(img, rng):
    return ImageOps.invert(img)


def _edges(img, rng):
    threshold = rng.randint(40, 90)
    edges = img.convert("L").filter(ImageFilter.FIND_EDGES)
    return edges.point(lambda v: 0 if v > threshold else 255).convert("RGB")


def _swirl(img, rng):
    angle = math.radians(rng.randint(60, 140))
    w, h = img.size
    cx, cy, radius = w / 2, h / 2, min(w, h) / 2
    src = img.load()
    out = Image.new("RGB", img.size)
    dst = out.load()
    for y in range(h):
        for x in range(w):
            dx, dy = x - cx, y - cy
            r = math.hypot(dx, dy)
            if r < radius:
                a = math.atan2(dy, dx) + angle * (1 - r / radius)
                sx, sy = int(cx + r * math.cos(a)), int(cy + r * math.sin(a))
                dst[x, y] = src[min(max(sx, 0), w - 1), min(max(sy, 0), h - 1)]
            else:
                dst[x, y] = src[x, y]
    return out


def _tiles(img, rng):
    w, h = img.size
    tw, th = w // 3, h // 3
    boxes = [
        (c * tw, r * th, (c + 1) * tw, (r + 1) * th) for r in range(3) for c in range(3)
    ]
    order = list(range(9))
    rng.shuffle(order)
    out = Image.new("RGB", img.size)
    for dst_i, src_i in enumerate(order):
        out.paste(img.crop(boxes[src_i]), boxes[dst_i][:2])
    return out


def _hue_shift(img, rng):
    shift = rng.randint(90, 270) * 255 // 360
    h, s, v = img.convert("HSV").split()
    h = h.point(lambda p: (p + shift) % 256)
    return Image.merge("HSV", (h, s, v)).convert("RGB")


_APPLY = {
    "pixelate": _pixelate,
    "blur": _blur,
    "posterize": _posterize,
    "invert": _invert,
    "edges": _edges,
    "swirl": _swirl,
    "tiles": _tiles,
    "hue_shift": _hue_shift,
}


def apply_filter(img: Image.Image, name: str, rng: random.Random) -> Image.Image:
    return _APPLY[name](img.convert("RGB"), rng)


def _encode(img: Image.Image, quality: int) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=quality, optimize=True)
    return buf.getvalue()


def apply_hardcore(image_bytes: bytes, seed: str) -> HardcoreResult:
    try:
        img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
    except Exception as e:
        raise ValueError("Image d'origine illisible") from e
    img.thumbnail(
        (MAX_SIDE, MAX_SIDE)
    )  # ≤ 512 AVANT les filtres : swirl est en O(pixels)
    names = choose_filters(seed)
    rng = random.Random(seed + ":params")
    for name in names:
        img = apply_filter(img, name, rng)
    data = _encode(img, 70)
    if len(data) > MAX_BYTES:
        data = _encode(img, 60)
    if len(data) > MAX_BYTES:
        img.thumbnail((384, 384))
        data = _encode(img, 60)
    return HardcoreResult(image_bytes=data, filters=names)


def to_data_url(result: HardcoreResult) -> str:
    return f"data:{result.mime};base64," + base64.b64encode(result.image_bytes).decode()
