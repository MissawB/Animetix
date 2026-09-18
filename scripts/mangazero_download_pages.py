# scripts/mangazero_download_pages.py
"""Télécharge les pages MangaZero retenues pour Sketchix depuis MangaDex.

Usage (racine du dépôt, venv du projet) :
  python scripts/mangazero_download_pages.py \
      --annotations data/mangazero/annotations.json \
      --pages data/mangazero/eligible_pages.json \
      --out data/mangazero/images [--delay 0.5]

Reprend le script `download_mangazero.py` du dépôt DiffSensei : chaque page
est deux images (`meta.url1`, `meta.url2`) concaténées côte à côte, écrites
sous `<out>/<image_path>` — l'arborescence qu'attend
`build_sketchix_subjects --pages-dir`. Ne télécharge QUE la liste `--pages`
(les pages dont une case est éligible, 1 312 sur 32 715 le 2026-09-18), avec
un délai entre requêtes et un User-Agent nominatif comme la politique de
MangaDex le demande. Reprenable : une page déjà écrite est sautée ; une URL
morte (les auteurs annoncent ~1/4 d'URLs disparues) est comptée, pas retentée.
"""

import argparse
import io
import json
import os
import sys
import time

import httpx
from PIL import Image

UA = "animetix-sketchix/0.1 (+https://animetix.xyz; contact: missaw.redfox@gmail.com)"


def fetch(client: httpx.Client, url: str) -> Image.Image | None:
    r = client.get(url)
    if r.status_code != 200 or not r.headers.get("content-type", "").startswith(
        "image"
    ):
        return None
    return Image.open(io.BytesIO(r.content)).convert("RGB")


def concat(a: Image.Image, b: Image.Image) -> Image.Image:
    h = max(a.height, b.height)
    out = Image.new("RGB", (a.width + b.width, h), "white")
    out.paste(a, (0, 0))
    out.paste(b, (a.width, 0))
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--annotations", required=True)
    ap.add_argument(
        "--pages", required=True, help="JSON : liste d'image_path à télécharger"
    )
    ap.add_argument("--out", required=True)
    ap.add_argument("--delay", type=float, default=0.5)
    a = ap.parse_args()
    wanted = set(json.load(open(a.pages, encoding="utf-8")))
    with open(a.annotations, encoding="utf-8") as f:
        pages = [p for p in json.load(f) if p["image_path"] in wanted]
    done = skipped = dead = 0
    with httpx.Client(
        headers={"User-Agent": UA}, timeout=30, follow_redirects=True
    ) as client:
        for i, p in enumerate(pages, 1):
            dst = os.path.join(a.out, p["image_path"])
            if os.path.exists(dst):
                skipped += 1
                continue
            meta = p.get("meta") or {}
            if not meta.get("url1") or not meta.get("url2"):
                dead += 1
                continue
            try:
                left, right = fetch(client, meta["url1"]), fetch(client, meta["url2"])
            except Exception:
                left = right = None
            if left is None or right is None:
                dead += 1
            else:
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                concat(left, right).save(dst, format="JPEG", quality=90)
                done += 1
            if i % 50 == 0:
                print(
                    f"{i}/{len(pages)} — écrites {done}, déjà là {skipped}, mortes {dead}",
                    flush=True,
                )
            time.sleep(a.delay)
    print(
        f"terminé : écrites {done}, déjà là {skipped}, mortes {dead}, sur {len(pages)}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
