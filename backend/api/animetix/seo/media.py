"""Métadonnées d'une fiche d'œuvre, tirées de la base."""

import html
import re

from django.core.cache import cache

from .metadata import PageMetadata, absolute_url

# Segments bornés à 64 caractères : un visiteur anonyme ne doit pas pouvoir
# fabriquer, via l'URL, des clés de cache négatif d'une heure et de longueur
# arbitraire dans le Redis qui sert aussi les sessions.
MEDIA_PATH_RE = re.compile(
    r"^/media/(?P<media_type>[^/]{1,64})/(?P<external_id>[^/]{1,64})/$"
)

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
    )


def resolve_media(canonical_path: str, lang: str):
    """``PageMetadata`` d'une fiche, ou ``None`` si le chemin n'en est pas une."""
    match = MEDIA_PATH_RE.match(canonical_path)
    if not match:
        return None
    media_type = match.group("media_type")
    external_id = match.group("external_id")
    key = f"seo:media:{lang}:{media_type}:{external_id}"
    cached = cache.get(key)
    if cached is not None:
        return cached or None
    built = _build(media_type, external_id, lang)
    # On cache aussi l'absence : un identifiant inexistant ne doit pas rejouer
    # la requête à chaque passage de robot.
    cache.set(key, built or False, CACHE_TTL)
    return built
