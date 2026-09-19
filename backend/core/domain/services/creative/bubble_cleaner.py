"""Blanchir l'intérieur d'une bulle de manga depuis sa boîte, sans diffusion.

Un nettoyeur de manga ne redessine pas une bulle : il blanchit son intérieur
et garde le contour. Mesuré en prod le 2026-09-19 sur deux planches réelles :
l'inpainting FLUX rendait la page déformée en 1024×1024 et **inventait du
texte** dans les bulles (« SANFY TUTOR.. », « YOLL.. »), après 8 min 50 de
lecture des shards depuis gcsfuse. Ce module fait le travail en quelques
millisecondes, au pixel près hors des bulles, sans GPU.

Méthode, par boîte (OwlV2, « speech bubble ») : binariser le papier (≥ 200),
remplir par diffusion depuis le pixel blanc le plus proche du centre — le
contour sombre borne le remplissage —, puis boucher les trous fermés de cette
région (les lettres). Intérieur et lettres deviennent blancs ; le contour, la
queue et tout ce qui est hors de la bulle ne bougent pas.
"""

from __future__ import annotations

from io import BytesIO
from typing import Iterable, Sequence

from PIL import Image, ImageDraw

PAPER = 200  # niveau de gris au-dessus duquel c'est du papier
INSIDE = 128  # marque de la région remplie
OUTSIDE = 64  # marque de ce qui touche le bord de la boîte


def _seed(binary: Image.Image) -> tuple[int, int] | None:
    """Le pixel de papier le plus proche du centre de la boîte."""
    w, h = binary.size
    px = binary.load()
    cx, cy = w // 2, h // 2
    for r in range(0, max(w, h)):
        for dx in range(-r, r + 1):
            for dy in (-r, r):
                for sx, sy in ((cx + dx, cy + dy), (cx + dy, cy + dx)):
                    if 0 <= sx < w and 0 <= sy < h and px[sx, sy] == 255:
                        return (sx, sy)
    return None


def bubble_mask(crop: Image.Image) -> Image.Image | None:
    """Masque (L, 255 = à blanchir) de l'intérieur d'une bulle, lettres comprises."""
    gray = crop.convert("L")
    w, h = gray.size
    binary = gray.point(lambda v: 255 if v >= PAPER else 0)
    seed = _seed(binary)
    if seed is None:
        return None
    region = binary.copy()
    ImageDraw.floodfill(region, seed, INSIDE)
    # Ce qui n'est pas la région et touche le bord est dehors ; le reste est
    # un trou fermé dans la région : une lettre.
    outside = region.point(lambda v: 255 if v != INSIDE else 0)
    border = (
        [(i, 0) for i in range(w)]
        + [(i, h - 1) for i in range(w)]
        + [(0, j) for j in range(h)]
        + [(w - 1, j) for j in range(h)]
    )
    for pt in border:
        if outside.getpixel(pt) == 255:
            ImageDraw.floodfill(outside, pt, OUTSIDE)
    rp, op = region.load(), outside.load()
    mask = Image.new("L", (w, h), 0)
    mp = mask.load()
    for j in range(h):
        for i in range(w):
            if rp[i, j] == INSIDE or op[i, j] == 255:
                mp[i, j] = 255
    return mask


def clear_bubbles(image_data: bytes, boxes: Iterable[Sequence[int]]) -> bytes:
    """La page avec l'intérieur de chaque boîte blanchi, en PNG sans perte."""
    img = Image.open(BytesIO(image_data)).convert("RGB")
    for box in boxes:
        x1, y1, x2, y2 = (int(v) for v in box)
        if x2 <= x1 or y2 <= y1:
            continue
        mask = bubble_mask(img.crop((x1, y1, x2, y2)))
        if mask is not None:
            img.paste((255, 255, 255), (x1, y1, x2, y2), mask)
    out = BytesIO()
    img.save(out, format="PNG")
    return out.getvalue()
