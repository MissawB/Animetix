"""Alimente `SketchixSubject` (kind="manga") depuis MangaZero.

MangaZero (HF `jianzongwu/MangaZero`, paper DiffSensei) publie SEULEMENT les
annotations : `image_path` = `<série>/<page>.jpg`, `frames[]` (bbox,
characters[type], dialogs, caption). Les pages s'obtiennent en suivant les
instructions du dépôt DiffSensei (https://github.com/jianzongwu/DiffSensei)
et sont passées ici en `--pages-dir` (même arborescence) — cette commande ne
télécharge jamais rien elle-même, les images sont l'entrée de l'opérateur.

Sélection : séries dont le slug correspond à un titre du catalogue Manga
(difflib ≥ 0,85, donc classées par popularité) ; par page, la case dominante
(≥ 35 % de la page, ≥ 1 personnage au visage net, ≤ 2 bulles). Recadrage,
768 px max, JPEG q85, storage par défaut sous `sketchix/manga/`. Idempotent
sur `source_ref`.
"""

import difflib
import io
import json
import os
import re
import unicodedata
from typing import Any, Dict, Iterable, Optional

from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand
from PIL import Image

from animetix.containers import get_container
from animetix.models import SketchixSubject

MIN_AREA_RATIO = 0.35
MAX_DIALOGS = 2
MAX_SIDE = 768
MATCH_THRESHOLD = 0.85


def normalise(s: str) -> str:
    """Minuscules, sans accents, alphanumérique + espaces — comparaison stable
    entre un slug MangaZero (`one-piece`) et un titre de catalogue (`One Piece`)."""
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


def match_series(slug: str, catalog_titles: Dict[str, dict]) -> Optional[dict]:
    """Le titre du catalogue le plus proche du slug, si la ressemblance dépasse
    le seuil — sinon la série n'a pas de rang connu et doit être ignorée.

    Compare aux TROIS titres d'une fiche (romaji, anglais, natif). Mesuré le
    2026-09-18 sur les 48 séries MangaZero : les slugs sont en anglais et le
    catalogue en romaji, 21 séries restaient sans rang — « attack-on-titan »
    ratait « Shingeki no Kyojin », « one-piece » tombait sur « ONE PIECE
    episode A » (0,64), « fullmetal-alchemist » sur « Full Metal Panic! ».
    """
    wanted = normalise(slug.replace("-", " "))
    best, best_ratio = None, 0.0
    for title, item in catalog_titles.items():
        for candidate in (title, item.get("title_english"), item.get("title_native")):
            if not candidate:
                continue
            ratio = difflib.SequenceMatcher(None, wanted, normalise(candidate)).ratio()
            if ratio > best_ratio:
                best, best_ratio = item, ratio
    return best if best_ratio >= MATCH_THRESHOLD else None


def dominant_frame(page: dict, page_w: int, page_h: int) -> Optional[dict]:
    """La plus grande case éligible de la page (≥ 35 % de la surface, un
    visage net, au plus 2 bulles) — ou None si aucune ne convient."""
    best, best_area = None, 0
    for frame in page.get("frames", []):
        x0, y0, x1, y1 = frame["bbox"]
        area = max(0, x1 - x0) * max(0, y1 - y0)
        if area < MIN_AREA_RATIO * page_w * page_h:
            continue
        if not any(c.get("type") == 0 for c in frame.get("characters", [])):
            continue
        if len(frame.get("dialogs", [])) > MAX_DIALOGS:
            continue
        if area > best_area:
            best, best_area = frame, area
    return best


def crop_frame(img: Image.Image, bbox: Iterable[int]) -> Image.Image:
    """Recadre sur la bbox de la case puis borne le plus grand côté à 768 px."""
    x0, y0, x1, y1 = [int(v) for v in bbox]
    out = img.convert("RGB").crop((x0, y0, x1, y1))
    out.thumbnail((MAX_SIDE, MAX_SIDE))
    return out


class Command(BaseCommand):
    help = "Alimente les cases de manga de Sketchix depuis MangaZero."

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument("--annotations", required=True)
        parser.add_argument("--pages-dir", required=True)
        parser.add_argument("--limit", type=int, default=800)
        parser.add_argument("--series", nargs="*", default=None)
        parser.add_argument("--dry-run", action="store_true")

    def handle(self, *args: Any, **opts: Any) -> None:
        with open(opts["annotations"], encoding="utf-8") as f:
            pages = json.load(f)
        catalog = get_container().core.catalog_service()
        items = (catalog.load_data("Manga") or {}).get("db", []) or []
        # rang = position dans le catalogue (trié par popularité)
        titles = {
            it["title"]: {**it, "rank": i}
            for i, it in enumerate(items)
            if it.get("title")
        }
        series_cache: Dict[str, Optional[dict]] = {}
        created = 0
        # Les annotations sont une entrée externe : un `image_path` en `../`
        # ne doit jamais faire lire un fichier hors de `--pages-dir`.
        root = os.path.normpath(opts["pages_dir"]) + os.sep
        for page in pages:
            if created >= opts["limit"]:
                break
            slug, _, filename = page["image_path"].partition("/")
            path = os.path.normpath(os.path.join(opts["pages_dir"], slug, filename))
            if not path.startswith(root):
                self.stderr.write(
                    self.style.WARNING(
                        f"image_path hors de --pages-dir, ignoré : {page['image_path']}"
                    )
                )
                continue
            if opts["series"] and slug not in opts["series"]:
                continue
            if slug not in series_cache:
                series_cache[slug] = match_series(slug, titles)
            match = series_cache[slug]
            if not match:
                continue
            if not os.path.exists(path):
                continue
            with Image.open(path) as img:
                frame = dominant_frame(page, img.width, img.height)
                if not frame:
                    continue
                idx = page["frames"].index(frame)
                source_ref = f"{page['image_path']}#f{idx}"
                if opts["dry_run"]:
                    self.stdout.write(
                        f"{source_ref}  ->  {match['title']} (rank {match['rank']})"
                    )
                    created += 1
                    continue
                if SketchixSubject.objects.filter(source_ref=source_ref).exists():
                    continue
                crop = crop_frame(img, frame["bbox"])
            buf = io.BytesIO()
            crop.save(buf, format="JPEG", quality=85, optimize=True)
            # Django assainit un `/` dans le `name` d'un ContentFile ; on ne peut
            # pas viser `sketchix/manga/<slug>/<page>_<n>.jpg` par ce biais (la
            # sous-arborescence par série reste hors périmètre du Task 3 déjà
            # fermé), donc le slug est aplati dans le nom de fichier.
            stem = os.path.splitext(filename)[0]
            name = f"{slug}_{stem}_{idx}.jpg"
            SketchixSubject.objects.create(
                kind="manga",
                title=match["title"],
                series_slug=slug,
                external_id=str(match["id"]),
                image=ContentFile(buf.getvalue(), name=name),
                caption=frame.get("caption") or "",
                rank=match["rank"],
                source_ref=source_ref,
            )
            created += 1
        self.stdout.write(self.style.SUCCESS(f"{created} case(s) traitée(s)"))
