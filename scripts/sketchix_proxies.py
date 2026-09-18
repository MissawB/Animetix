# scripts/sketchix_proxies.py
"""Fabrique des croquis PROXY pour calibrer Sketchix sans dessinateur.

Usage (depuis la racine du dépôt, venv du projet) :
  python scripts/sketchix_proxies.py --reference tanjirou.png --out dossier/ [--name tanjirou]

Produit six images 512×512 sur fond blanc, à passer en `--sketches` à
`scripts/sketchix_calibrate.py` :

- `clean`   : contours fins (Canny), le joueur appliqué ;
- `rough`   : contours épais simplifiés (réduit ×3 puis dilaté), le joueur moyen ;
- `shaky`   : contours déplacés par un champ aléatoire lissé, le trait tremblé ;
- `blob`    : silhouette externe seule, le joueur perdu ;
- `poster`  : aplats de couleur (k-means 6), un coloriage rapide ;
- `cartoon` : aplats + contours noirs, un coloriage appliqué.

Les quatre premiers sont en NOIR sur blanc, comme le canvas du jeu
(`INK = '#000000'`, sketchEngine.ts) ; les deux derniers supposent un canvas
qui aurait de la couleur. Mesure 3 du 2026-09-18 (spec v2, section 9) : sur
du trait noir, CCIP ne sépare pas le bon personnage d'un autre ni d'un
gribouillis ; avec des aplats colorés, il le fait nettement.
"""

import argparse
import os
import sys

import cv2
import numpy as np
from PIL import Image

SIZE = 512


def load_rgb(src: str) -> np.ndarray:
    im = Image.open(src).convert("RGB")
    im.thumbnail((SIZE, SIZE))
    return np.array(im)


def on_canvas(a: np.ndarray) -> Image.Image:
    """Centre `a` (gris ou RGB) sur un canvas blanc SIZE×SIZE."""
    if a.ndim == 2:
        a = cv2.cvtColor(a, cv2.COLOR_GRAY2RGB)
    h, w = a.shape[:2]
    out = np.full((SIZE, SIZE, 3), 255, np.uint8)
    y, x = (SIZE - h) // 2, (SIZE - w) // 2
    out[y : y + h, x : x + w] = a
    return Image.fromarray(out)


def edges(g: np.ndarray, blur: int = 3, lo: int = 60, hi: int = 160) -> np.ndarray:
    return cv2.Canny(cv2.GaussianBlur(g, (blur, blur), 0), lo, hi)


def clean(g: np.ndarray) -> Image.Image:
    e = cv2.dilate(edges(g), np.ones((2, 2), np.uint8))
    return on_canvas(255 - e)


def rough(g: np.ndarray) -> Image.Image:
    small = cv2.resize(g, (g.shape[1] // 3, g.shape[0] // 3))
    e = edges(small, 5, 40, 120)
    e = cv2.resize(e, (g.shape[1], g.shape[0]), interpolation=cv2.INTER_NEAREST)
    return on_canvas(255 - cv2.dilate(e, np.ones((4, 4), np.uint8)))


def shaky(g: np.ndarray, seed: int = 3, amplitude: float = 40.0) -> Image.Image:
    e = edges(g)
    rnd = np.random.RandomState(seed)
    h, w = e.shape
    dx = cv2.GaussianBlur(rnd.randn(h, w).astype(np.float32), (0, 0), 12) * amplitude
    dy = cv2.GaussianBlur(rnd.randn(h, w).astype(np.float32), (0, 0), 12) * amplitude
    mx = (np.tile(np.arange(w), (h, 1)) + dx).astype(np.float32)
    my = (np.tile(np.arange(h)[:, None], (1, w)) + dy).astype(np.float32)
    e = cv2.remap(e, mx, my, cv2.INTER_NEAREST, borderValue=0)
    return on_canvas(255 - cv2.dilate(e, np.ones((3, 3), np.uint8)))


def blob(g: np.ndarray) -> Image.Image:
    _, t = cv2.threshold(
        cv2.GaussianBlur(g, (9, 9), 0), 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU
    )
    cnts, _ = cv2.findContours(255 - t, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    out = np.zeros_like(g)
    cv2.drawContours(out, [c for c in cnts if cv2.contourArea(c) > 800], -1, 255, 5)
    return on_canvas(255 - out)


def poster(a: np.ndarray, k: int = 6) -> np.ndarray:
    small = cv2.resize(a, (a.shape[1] // 4, a.shape[0] // 4))
    z = small.reshape(-1, 3).astype(np.float32)
    crit = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 20, 1.0)
    _, lab, cent = cv2.kmeans(z, k, None, crit, 3, cv2.KMEANS_PP_CENTERS)
    q = cent[lab.flatten()].reshape(small.shape).astype(np.uint8)
    q = cv2.medianBlur(q, 5)
    return cv2.resize(q, (a.shape[1], a.shape[0]), interpolation=cv2.INTER_NEAREST)


def cartoon(a: np.ndarray) -> np.ndarray:
    p = poster(a, 8)
    g = cv2.cvtColor(a, cv2.COLOR_RGB2GRAY)
    e = cv2.dilate(edges(g), np.ones((2, 2), np.uint8))
    p[e > 0] = 0
    return p


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--reference", required=True, help="image du sujet (chemin local)")
    ap.add_argument("--out", required=True, help="dossier de sortie")
    ap.add_argument(
        "--name", default=None, help="préfixe des fichiers (défaut : nom du fichier)"
    )
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    name = a.name or os.path.splitext(os.path.basename(a.reference))[0]
    rgb = load_rgb(a.reference)
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    outputs = {
        "clean": clean(gray),
        "rough": rough(gray),
        "shaky": shaky(gray),
        "blob": blob(gray),
        "poster": on_canvas(poster(rgb)),
        "cartoon": on_canvas(cartoon(rgb)),
    }
    for kind, im in outputs.items():
        path = os.path.join(a.out, f"sketch_{name}_{kind}.png")
        im.save(path)
        print(path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
