"""Ce que la base sait vraiment d'une personne du catalogue.

Deux `media_type` désignent des personnes : `Character` (35 000 fiches
AniList) et `Actor` (314 acteurs TMDB, en prises de vues réelles — pas des
seiyuu). Le sérialiseur générique ne sert pas leur `metadata`, donc les pages
n'avaient rien d'autre que le nom, le portrait, la biographie et les favoris ;
elles comblaient avec des valeurs inventées (« Archétype : Analytique »,
« Source certifiée Nexus »). Ce module expose les deux seuls faits
supplémentaires que la base porte, sans rien composer :

- pour un personnage, les œuvres dont il vient — `metadata.origin` est le
  titre de l'œuvre tel qu'AniList le donne, résolu ici contre les fiches,
  suffixe d'année compris (l'inverse exact de `MediaCharactersView`) ;
- pour un acteur, les titres `known_for` de TMDB, tels quels : aucun ne
  correspond à un film du catalogue (mesuré sur les 941 titres), donc ce
  sont des mots, pas des liens.
"""

import re

from django.db.models import Q

WORK_TYPES = ("Anime", "Manga", "Movie")
YEAR_SUFFIX_RE = re.compile(r"\s*\(\d{4}\)$")
MAX_WORKS = 6
MAX_KNOWN_FOR = 10
# Le casting principal que la fiche affiche d'abord (`CHARACTERS_PAGE_SIZE`
# côté React) : c'est aussi ce que le pré-rendu serveur en montre.
MAIN_CHARACTERS = 18


def characters_of(work):
    """Les personnages d'une œuvre, du plus populaire au moins populaire.

    Une seule requête pour l'API de la fiche (`MediaCharactersView`) et pour son
    pré-rendu serveur : les deux ne peuvent pas diverger sur QUI est affiché.
    Le match porte aussi sur le titre sans suffixe d'année — les héros de
    HUNTER×HUNTER portent origin « HUNTER×HUNTER », la fiche 2011 s'intitule
    « HUNTER×HUNTER (2011) »."""
    from django.db.models import F

    from .models import MediaItem

    base_title = YEAR_SUFFIX_RE.sub("", work.title)
    return MediaItem.objects.filter(
        media_type="Character",
        metadata__origin__in=list({work.title, base_title}),
    ).order_by(F("popularity").desc(nulls_last=True))


def appears_in(character) -> list[dict]:
    """Les œuvres d'un personnage, anime avant manga avant film, six au plus."""
    origin = str((character.metadata or {}).get("origin") or "").strip()
    if not origin:
        return []
    from .models import MediaItem

    candidates = (
        MediaItem.objects.filter(media_type__in=WORK_TYPES)
        .filter(Q(title=origin) | Q(title__startswith=f"{origin} ("))
        .only("external_id", "media_type", "title", "image_url", "release_year")
    )
    works = [w for w in candidates if YEAR_SUFFIX_RE.sub("", w.title) == origin]
    works.sort(key=lambda w: (WORK_TYPES.index(w.media_type), w.release_year or 0))
    return [
        {
            "id": w.external_id,
            "media_type": w.media_type,
            "title": w.title,
            "image": w.image_url,
            "year": w.release_year,
        }
        for w in works[:MAX_WORKS]
    ]


def known_for(actor) -> list[str]:
    titles = (actor.metadata or {}).get("known_for") or []
    return [str(t) for t in titles if t][:MAX_KNOWN_FOR]


def person_details(item) -> dict:
    """Les clés à ajouter à la réponse de détail ; vide pour une œuvre."""
    if item.media_type == "Character":
        return {"appears_in": appears_in(item)}
    if item.media_type == "Actor":
        return {"known_for": known_for(item)}
    return {}
