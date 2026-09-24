"""Traduit en français les synopsis des fiches les plus populaires, une fois.

    python backend/api/manage.py translate_synopses [--media anime] [--limit 500] [--dry-run]

Étape D de la spec `docs/specs/2026-09-24-adsense-fiches-enrichies-design.md`.
Mesuré en prod le 2026-09-24 : 0 / 2 184 anime avaient un `synopsis_fr`, donc
chaque fiche /fr/ portait un texte anglais sous une interface française — et
`seo.media.is_rich` refuse l'index à une page française sans synopsis français.

Traduit par le LLM du brain (27B), stocké dans `synopsis_fr`, jamais à la volée
(la traduction Gemini de la fiche à l'ouverture a été retirée pour sa lenteur).
Idempotente : une fiche déjà traduite n'est jamais retraduite, on peut relancer
après une coupure. Chaque traduction est VALIDÉE avant écriture (balise de
réflexion et préambule retirés, texte français, longueur plausible) ; un échec
du moteur sur une fiche n'arrête pas les suivantes.
"""

import re
import time

from django.core.management.base import BaseCommand
from django.db import close_old_connections

MEDIA = {"anime": "Anime", "manga": "Manga"}
MIN_SOURCE_WORDS = 60  # = seo.media.MIN_SYNOPSIS_WORDS : en dessous, inutile
MIN_RATIO, MAX_RATIO = 0.6, 1.8  # mots FR / mots EN d'une traduction plausible

SYSTEM = (
    "Tu es traducteur littéraire spécialisé en animation japonaise. "
    "Tu traduis de l'anglais vers le français, fidèlement, sans rien ajouter."
)
PROMPT = (
    "Traduis ce synopsis en français. Garde les noms propres tels quels. "
    "Rends UNIQUEMENT la traduction, en prose, sans titre, sans préambule, "
    "sans commentaire, sans mise en forme markdown.\n\n{text}"
)

THOUGHT_RE = re.compile(r"<thought>.*?</thought>", re.S | re.I)
PREAMBLE_RE = re.compile(r"^\s*(voici|voilà|traduction)\b[^\n]*:\s*\n+", re.I)
TAG_RE = re.compile(r"<[^>]+>")
FR_MARKERS = re.compile(r"\b(le|la|les|des|du|une|et|est|dans|pour|qui|sa|son)\b", re.I)
EN_MARKERS = re.compile(r"\b(the|and|of|is|his|her|with|who|to|in|that)\b", re.I)


def _llm_service():
    from animetix.containers import get_container  # noqa: E402

    return get_container().agentic.llm_service()


def _source(item) -> str:
    raw = item.synopsis_en or item.description or ""
    from animetix.seo.media import clean_synopsis  # noqa: E402

    return clean_synopsis(raw, limit=100_000)


def clean_translation(raw: str) -> str:
    """Ce que le modèle rend, sans sa réflexion ni son préambule."""
    text = str(raw or "")
    if "</thought>" in text.lower():
        text = THOUGHT_RE.sub("", text)
        text = text.split("</thought>")[-1]
    text = PREAMBLE_RE.sub("", text.strip())
    text = TAG_RE.sub(" ", text).replace("**", "")
    return re.sub(r"[ \t]+", " ", text).strip()


def plausible(source: str, translation: str) -> bool:
    """Français, et d'une longueur comparable à l'original."""
    src, dst = len(source.split()), len(translation.split())
    if not dst or not src:
        return False
    if not MIN_RATIO <= dst / src <= MAX_RATIO:
        return False
    return len(FR_MARKERS.findall(translation)) > len(EN_MARKERS.findall(translation))


class Command(BaseCommand):
    help = "Traduit en français les synopsis anglais des fiches les plus populaires."

    def add_arguments(self, parser):
        parser.add_argument("--media", default="anime", choices=sorted(MEDIA))
        parser.add_argument("--limit", type=int, default=500)
        parser.add_argument("--dry-run", action="store_true")

    def handle(self, *args, **options):
        from django.db.models import Q

        from animetix.models import MediaItem

        llm = _llm_service()
        candidates = (
            MediaItem.objects.filter(media_type=MEDIA[options["media"]])
            .filter(Q(synopsis_fr__isnull=True) | Q(synopsis_fr=""))
            .order_by("-popularity", "external_id")
        )
        done = rejected = failed = 0
        for item in candidates.iterator():
            if done >= options["limit"]:
                break
            source = _source(item)
            if len(source.split()) < MIN_SOURCE_WORDS:
                continue
            started = time.monotonic()
            try:
                raw = llm.generate(PROMPT.format(text=source), SYSTEM)
            except Exception as exc:  # moteur en panne sur CETTE fiche
                failed += 1
                self.stderr.write(f"{item.external_id} : échec du moteur ({exc})")
                continue
            translation = clean_translation(getattr(raw, "text", raw))
            if not plausible(source, translation):
                rejected += 1
                self.stderr.write(
                    f"{item.external_id} : traduction rejetée "
                    f"({len(translation.split())} mots pour {len(source.split())})"
                )
                continue
            done += 1
            if not options["dry_run"]:
                close_old_connections()  # Neon ferme une connexion muette
                item.synopsis_fr = translation
                item.save(update_fields=["synopsis_fr"])
            self.stdout.write(
                f"{item.external_id} {item.title[:40]} : "
                f"{len(translation.split())} mots en {time.monotonic() - started:.0f} s"
            )
            self.stdout.flush()
        self.stdout.write(
            f"traduits {done}, rejetés {rejected}, échecs du moteur {failed}"
            + (" (à blanc)" if options["dry_run"] else "")
        )
