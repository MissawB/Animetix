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

# Les fiches de personnes ont leur propre route (`/character/422/`,
# `/staff/18897/`) ; `/media/Character/422/` reste servi mais son canonical
# pointe vers elle, comme un alias. Les deux chemins partagent le cache.
PERSON_PATH_RE = re.compile(
    r"^/(?P<route>character|staff)/(?P<external_id>[^/]{1,64})/$"
)
PERSON_ROUTES = {"character": "Character", "staff": "Actor"}
PERSON_PATHS = {"Character": "/character/{id}/", "Actor": "/staff/{id}/"}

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
    "fr": {
        "synopsis": "Synopsis",
        "facts": "Fiche technique",
        "genres": "Genres",
        "portrait": "Portrait",
        "appears_in": "Apparaît dans",
        "known_for": "Connu pour",
        "characters": "Personnages",
        "rating": "Note",
        "studio": "Studio",
        "author": "Auteur",
        "popularity": "Popularité",
        "themes": "Thèmes",
        "neighbours": "Proches selon Animetix",
    },
    "en": {
        "synopsis": "Synopsis",
        "facts": "Details",
        "genres": "Genres",
        "portrait": "Portrait",
        "appears_in": "Appears in",
        "known_for": "Known for",
        "characters": "Characters",
        "rating": "Rating",
        "studio": "Studio",
        "author": "Author",
        "popularity": "Popularity",
        "themes": "Themes",
        "neighbours": "Close to it, by Animetix",
    },
}
MEDIA_TYPE_LABELS = {
    "fr": {
        "Anime": "Série animée",
        "Movie": "Film",
        "Manga": "Manga",
        "Character": "Personnage",
        "Actor": "Acteur",
    },
    "en": {
        "Anime": "TV series",
        "Movie": "Film",
        "Manga": "Manga",
        "Character": "Character",
        "Actor": "Actor",
    },
}
YEAR_LABELS = {"fr": "Année de sortie", "en": "Release year"}
TYPE_LABELS = {"fr": "Type", "en": "Type"}
# Les thèmes affichés par la fiche : les premiers tags AniList, dans leur rang.
# Même plafond que `MAX_THEMES` dans `MediaDetailPage.tsx`.
MAX_THEMES = 10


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

    if item.media_type in PERSON_PATHS:
        return _person_sections(item, labels, lang)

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
    faits.extend(_colophon(item, labels, lang))
    if faits:
        sections.append({"heading": labels["facts"], "items": faits})

    characters = _main_characters(item)
    if characters:
        sections.append({"heading": labels["characters"], "items": characters})

    metadata = item.metadata or {}
    themes = [str(t) for t in (metadata.get("tags") or []) if t][:MAX_THEMES]
    if themes:
        sections.append({"heading": labels["themes"], "items": themes})

    neighbours = [
        str(n.get("title"))
        for n in (metadata.get("neighbours") or [])
        if n.get("title")
    ]
    if neighbours:
        sections.append({"heading": labels["neighbours"], "items": neighbours})

    return sections


def _colophon(item, labels: dict, lang: str) -> list:
    """Le colophon de la fiche React (`MediaDetailPage.tsx`, `Colophon`) :
    note sur 100 à une décimale, premier studio, auteur, popularité au format
    `toLocaleString('fr-FR')` (espace fine insécable). L'année y figure aussi,
    elle est déjà dans la fiche technique ci-dessus."""
    metadata = item.metadata or {}
    faits = []
    if item.rating is not None:
        faits.append(f"{labels['rating']} : {float(item.rating):.1f} / 100")
    studio = next(iter(dict.fromkeys(metadata.get("studios") or [])), None)
    if studio:
        faits.append(f"{labels['studio']} : {studio}")
    if metadata.get("author"):
        faits.append(f"{labels['author']} : {metadata['author']}")
    if item.popularity is not None:
        faits.append(
            f"{labels['popularity']} : {int(item.popularity):,}".replace(",", "\u202f")
        )
    return faits


def _main_characters(item) -> list:
    """Le casting principal, tel que la grille de la fiche l'affiche d'abord."""
    from animetix.people import MAIN_CHARACTERS, characters_of

    return [c.title for c in characters_of(item)[:MAIN_CHARACTERS]]


def _person_sections(item, labels: dict, lang: str) -> list:
    """Une personne : son portrait, puis ce que la base sait d'elle — les
    œuvres d'un personnage, les titres TMDB d'un acteur. Rien d'autre n'est
    affiché, donc rien d'autre n'est pré-rendu."""
    from animetix.people import appears_in, known_for

    sections = []
    portrait = _full_synopsis(item, lang)
    if portrait:
        sections.append({"heading": labels["portrait"], "paragraphs": [portrait]})
    if item.media_type == "Character":
        works = [w["title"] for w in appears_in(item)]
        if works:
            sections.append({"heading": labels["appears_in"], "items": works})
    else:
        titles = known_for(item)
        if titles:
            sections.append({"heading": labels["known_for"], "items": titles})
    return sections


def _person_jsonld(item, title, canonical, lang):
    """Un acteur est une personne réelle : `Person`. Un personnage n'est ni
    une personne ni une œuvre — schema.org n'a pas de type pour lui, donc
    seul le fil d'Ariane est émis plutôt qu'un `CreativeWork` faux."""
    blocks = []
    if item.media_type == "Actor":
        person = {
            "@context": "https://schema.org",
            "@type": "Person",
            "name": title,
            "url": canonical,
        }
        if item.image_url:
            person["image"] = item.image_url
        blocks.append(person)
    blocks.append(_breadcrumb(item, title, canonical, lang))
    return blocks


def _breadcrumb(item, title, canonical, lang):
    type_label = MEDIA_TYPE_LABELS.get(lang, MEDIA_TYPE_LABELS["fr"]).get(
        item.media_type, item.media_type
    )
    return {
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
                "name": type_label,
                "item": absolute_url(f"/{lang}/explore/"),
            },
            {"@type": "ListItem", "position": 3, "name": title, "item": canonical},
        ],
    }


def _jsonld(item, title, description, canonical, lang):
    if item.media_type in PERSON_PATHS:
        return _person_jsonld(item, title, canonical, lang)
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
    return [work, _breadcrumb(item, title, canonical, lang)]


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
            "rating",
            "popularity",
            "metadata",
        )
        .first()
    )
    if item is None:
        return None

    sections = _sections(item, lang)
    title = _titles(item, lang)
    description = _descriptions(item, lang)
    path = PERSON_PATHS.get(media_type, "/media/{type}/{id}/").format(
        type=media_type, id=external_id
    )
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
        sections=sections,
        indexable=is_rich(item, lang),
    )


# --- Étape C : une fiche n'est indexable que si elle est riche --------------
#
# Deux refus AdSense pour « contenu à faible valeur » (06/09 puis 24/09/2026).
# Le premier a sorti toutes les fiches de l'index ; on les rouvre une par une.
# Spec : docs/specs/2026-09-24-adsense-fiches-enrichies-design.md.
MIN_SYNOPSIS_WORDS = 60
MIN_EXTRA_SECTIONS = 3


def _own_synopsis(item, lang: str) -> str:
    """Le synopsis DANS la langue servie, sans repli : un texte anglais sous
    une interface française ne rend pas la page française riche."""
    raw = item.synopsis_fr if lang == "fr" else (item.synopsis_en or item.description)
    return clean_synopsis(raw or "", limit=100_000)


def _rich_sections(item) -> int:
    """Les sections qui comptent pour la richesse, lues sur l'objet SEUL.

    Mesuré sur une candidate le 2026-09-25 : `sitemap-anime.xml` mettait 210 s
    et ne rendait aucune fiche, parce que la richesse relançait la requête des
    personnages (balayage JSON sans index sur 35 000 lignes) pour chacune des
    600 fiches et dans chaque langue. Les personnages restent affichés et
    pré-rendus ; ils ne comptent simplement pas ici. Fiche technique (toujours
    là : le type), thèmes, voisins d'Animetix.
    """
    metadata = item.metadata or {}
    return 1 + bool(metadata.get("tags")) + bool(metadata.get("neighbours"))


def is_rich(item, lang: str) -> bool:
    """Synopsis d'au moins 60 mots dans la langue servie, et au moins trois
    sections au-delà du synopsis. Aucune requête : c'est ce qui permet au
    sitemap de l'évaluer sur des centaines de fiches. Un seul prédicat pour le
    `robots` et pour le sitemap."""
    if item.media_type in PERSON_PATHS:
        return False
    if len(_own_synopsis(item, lang).split()) < MIN_SYNOPSIS_WORDS:
        return False
    return _rich_sections(item) >= MIN_EXTRA_SECTIONS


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

    if media_pages_indexable() and meta.indexable:
        return meta
    # `follow` et non `nofollow` : la page sort de l'index, mais ses liens
    # continuent d'irriguer le crawl des pages qu'on veut, elles, indexées.
    return replace(meta, robots="noindex,follow")


def resolve_media(canonical_path: str, lang: str):
    """``PageMetadata`` d'une fiche ou d'un chapitre, ou ``None`` sinon."""
    chapter = CHAPTER_PATH_RE.match(canonical_path)
    if chapter:
        return _resolve_chapter(chapter, lang)
    person = PERSON_PATH_RE.match(canonical_path)
    match = person or MEDIA_PATH_RE.match(canonical_path)
    if not match:
        return None
    media_type = (
        PERSON_ROUTES[person.group("route")] if person else match.group("media_type")
    )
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
