"""Métadonnées d'une fiche d'œuvre, tirées de la base."""

import html
import re
from dataclasses import replace

from django.core.cache import cache

from .metadata import PageMetadata, absolute_url

# Segments bornés à 64 caractères : un visiteur anonyme ne doit pas pouvoir
# fabriquer, via l'URL, des clés de cache négatif d'une heure et de longueur
# arbitraire dans le Redis qui sert aussi les sessions.
MEDIA_PATH_RE = re.compile(
    r"^/media/(?P<media_type>[^/]{1,64})/(?P<external_id>[^/]{1,64})/$"
)

# Route du LECTEUR : `/media/manga/<id>/<chapitre>/`, trois segments, `manga`
# en minuscule (c'est la route React, pas le `media_type`). `mediaId` est un
# identifiant du CATALOGUE — le lecteur charge `/api/v1/media/Manga/<id>/` —
# donc le serveur peut nommer le manga sans toucher à Suwayomi, ni réveiller
# la VM pour un passage de robot. Le numéro accepte une décimale : les
# chapitres bonus (12.5) existent. Mesuré le 2026-09-11 : sans ce motif, tout
# chapitre de tout manga servait « Manga — Animetix ».
CHAPTER_PATH_RE = re.compile(
    r"^/media/manga/(?P<external_id>[^/]{1,64})/(?P<chapter>\d{1,6}(?:\.\d{1,3})?)/$"
)
CHAPTER_LABELS = {"fr": "Chapitre", "en": "Chapter"}

SCHEMA_TYPES = {"Anime": "TVSeries", "Movie": "Movie", "Manga": "Book"}
OG_TYPES = {"Anime": "video.tv_show", "Movie": "video.movie", "Manga": "book"}

TAG_RE = re.compile(r"<[^>]+>")
WHITESPACE_RE = re.compile(r"\s+")
CACHE_TTL = 3600


def clean_synopsis(raw: str, limit: int = 155) -> str:
    """Les synopsis AniList portent du HTML (`<br>`, `<i>`) et des entités."""
    if not raw:
        return ""
    text = WHITESPACE_RE.sub(" ", html.unescape(TAG_RE.sub(" ", raw))).strip()
    if len(text) <= limit:
        return text
    cut = text[:limit].rsplit(" ", 1)[0].rstrip(" ,;:.")
    return f"{cut}…"


def _titles(item, lang):
    if lang == "en":
        return item.title_english or item.title
    return item.title


def _descriptions(item, lang):
    if lang == "en":
        raw = item.synopsis_en or item.synopsis_fr or item.description
    else:
        raw = item.synopsis_fr or item.synopsis_en or item.description
    return clean_synopsis(raw or "")


# Libellés des sections d'une fiche. Deux langues, pas de composition : un
# `<h2>` fabriqué depuis un nom de champ se lirait comme du texte de machine.
SECTION_LABELS = {
    "fr": {"synopsis": "Synopsis", "facts": "Fiche technique", "genres": "Genres"},
    "en": {"synopsis": "Synopsis", "facts": "Details", "genres": "Genres"},
}
MEDIA_TYPE_LABELS = {
    "fr": {"Anime": "Série animée", "Movie": "Film", "Manga": "Manga"},
    "en": {"Anime": "TV series", "Movie": "Film", "Manga": "Manga"},
}
YEAR_LABELS = {"fr": "Année de sortie", "en": "Release year"}
TYPE_LABELS = {"fr": "Type", "en": "Type"}


def _full_synopsis(item, lang: str) -> str:
    """Le synopsis entier, contrairement à la description ``<meta>`` qui est
    coupée à 155 caractères pour tenir dans un extrait de résultat."""
    if lang == "en":
        raw = item.synopsis_en or item.synopsis_fr or item.description
    else:
        raw = item.synopsis_fr or item.synopsis_en or item.description
    # `limit` très haut plutôt que pas de nettoyage : le HTML d'AniList
    # (`<br>`, `<i>`) et ses entités doivent disparaître dans tous les cas.
    return clean_synopsis(raw or "", limit=100_000)


def _sections(item, lang: str) -> list:
    """Le contenu de la fiche, tel que la page l'affiche — et rien d'autre.

    Aucun texte n'est écrit ici pour le robot : synopsis, type, année et genres
    sont les champs que le composant React rend lui-même. C'est la condition qui
    fait de ce pré-rendu un pré-rendu et non du cloaking (voir `seo/body.py`).
    """
    labels = SECTION_LABELS.get(lang, SECTION_LABELS["fr"])
    sections = []

    synopsis = _full_synopsis(item, lang)
    if synopsis:
        sections.append({"heading": labels["synopsis"], "paragraphs": [synopsis]})

    faits = []
    type_label = MEDIA_TYPE_LABELS.get(lang, MEDIA_TYPE_LABELS["fr"]).get(
        item.media_type, item.media_type
    )
    if type_label:
        faits.append(f"{TYPE_LABELS.get(lang, TYPE_LABELS['fr'])} : {type_label}")
    if item.release_year:
        faits.append(
            f"{YEAR_LABELS.get(lang, YEAR_LABELS['fr'])} : {item.release_year}"
        )
    genres = [str(g) for g in ((item.metadata or {}).get("genres") or []) if g]
    if genres:
        faits.append(f"{labels['genres']} : {', '.join(genres)}")
    if faits:
        sections.append({"heading": labels["facts"], "items": faits})

    return sections


def _jsonld(item, title, description, canonical, lang):
    schema_type = SCHEMA_TYPES.get(item.media_type, "CreativeWork")
    work = {
        "@context": "https://schema.org",
        "@type": schema_type,
        "name": title,
        "url": canonical,
    }
    if description:
        work["description"] = description
    if item.image_url:
        work["image"] = item.image_url
    if item.release_year:
        work["datePublished"] = str(item.release_year)
    genres = (item.metadata or {}).get("genres") or []
    if genres:
        work["genre"] = genres
    # Pas d'aggregateRating : aucun compteur d'avis n'existe dans le modèle.
    breadcrumb = {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {
                "@type": "ListItem",
                "position": 1,
                "name": "Animetix",
                "item": absolute_url(f"/{lang}/"),
            },
            {
                "@type": "ListItem",
                "position": 2,
                "name": item.media_type,
                "item": absolute_url(f"/{lang}/explore/"),
            },
            {"@type": "ListItem", "position": 3, "name": title, "item": canonical},
        ],
    }
    return [work, breadcrumb]


def _build(media_type: str, external_id: str, lang: str):
    from animetix.models.catalog import MediaItem

    item = (
        MediaItem.objects.filter(media_type=media_type, external_id=external_id)
        .only(
            "external_id",
            "media_type",
            "title",
            "title_english",
            "synopsis_fr",
            "synopsis_en",
            "description",
            "image_url",
            "release_year",
            "metadata",
        )
        .first()
    )
    if item is None:
        return None

    title = _titles(item, lang)
    description = _descriptions(item, lang)
    path = f"/media/{media_type}/{external_id}/"
    canonical = absolute_url(f"/{lang}{path}")
    alternates = {
        "fr": absolute_url(f"/fr{path}"),
        "en": absolute_url(f"/en{path}"),
    }
    alternates["x-default"] = alternates["fr"]
    return PageMetadata(
        title=f"{title} — Animetix",
        description=description,
        canonical=canonical,
        alternates=alternates,
        image=item.image_url or "",
        og_type=OG_TYPES.get(media_type, "website"),
        jsonld=_jsonld(item, title, description, canonical, lang),
        heading=title,
        sections=_sections(item, lang),
    )


def _build_chapter(external_id: str, chapter: str, lang: str):
    from animetix.models.catalog import MediaItem

    item = (
        MediaItem.objects.filter(media_type="Manga", external_id=external_id)
        .only(
            "external_id",
            "title",
            "title_english",
            "synopsis_fr",
            "synopsis_en",
            "description",
            "image_url",
        )
        .first()
    )
    if item is None:
        return None

    title = _titles(item, lang)
    label = CHAPTER_LABELS.get(lang, CHAPTER_LABELS["fr"])
    heading = f"{title} — {label} {chapter}"
    path = f"/media/manga/{external_id}/{chapter}/"
    alternates = {
        "fr": absolute_url(f"/fr{path}"),
        "en": absolute_url(f"/en{path}"),
    }
    alternates["x-default"] = alternates["fr"]
    return PageMetadata(
        title=f"{heading} — Animetix",
        description=_descriptions(item, lang),
        canonical=absolute_url(f"/{lang}{path}"),
        alternates=alternates,
        # Des scans tiers : jamais indexés, quel que soit MEDIA_PAGES_INDEXABLE
        # (d'où l'absence de `_with_indexing_policy` sur ce chemin). `follow`
        # reste : les liens du lecteur irriguent le crawl des fiches.
        robots="noindex,follow",
        image=item.image_url or "",
        og_type="book",
        heading=heading,
    )


def _resolve_chapter(match, lang: str):
    external_id = match.group("external_id")
    chapter = match.group("chapter")
    key = f"seo:chapter:{lang}:{external_id}:{chapter}"
    cached = cache.get(key)
    if cached is not None:
        return cached or None
    built = _build_chapter(external_id, chapter, lang)
    cache.set(key, built or False, CACHE_TTL)
    return built


def _with_indexing_policy(meta: PageMetadata) -> PageMetadata:
    """Pose le ``robots`` de la fiche selon ``MEDIA_PAGES_INDEXABLE``.

    Appliqué APRÈS le cache, et jamais dans ``_build`` : une ``PageMetadata``
    porte alors la même valeur quel que soit le réglage, et basculer le drapeau
    prend effet tout de suite au lieu d'attendre l'expiration d'un cache d'une
    heure — voire, en Redis partagé, d'être servi à l'envers pendant ce temps.
    """
    from animetix.sitemaps import media_pages_indexable

    if media_pages_indexable():
        return meta
    # `follow` et non `nofollow` : la page sort de l'index, mais ses liens
    # continuent d'irriguer le crawl des pages qu'on veut, elles, indexées.
    return replace(meta, robots="noindex,follow")


def resolve_media(canonical_path: str, lang: str):
    """``PageMetadata`` d'une fiche ou d'un chapitre, ou ``None`` sinon."""
    chapter = CHAPTER_PATH_RE.match(canonical_path)
    if chapter:
        return _resolve_chapter(chapter, lang)
    match = MEDIA_PATH_RE.match(canonical_path)
    if not match:
        return None
    media_type = match.group("media_type")
    external_id = match.group("external_id")
    key = f"seo:media:{lang}:{media_type}:{external_id}"
    cached = cache.get(key)
    if cached is not None:
        return _with_indexing_policy(cached) if cached else None
    built = _build(media_type, external_id, lang)
    # On cache aussi l'absence : un identifiant inexistant ne doit pas rejouer
    # la requête à chaque passage de robot.
    cache.set(key, built or False, CACHE_TTL)
    return _with_indexing_policy(built) if built else None
