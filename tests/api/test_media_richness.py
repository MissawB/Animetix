"""Étape C de la spec « fiches enrichies » : une fiche n'est indexable que si
elle est RICHE dans la langue servie.

Deux refus AdSense pour « contenu à faible valeur » (06/09 puis 24/09/2026).
Le premier a sorti toutes les fiches de l'index ; celui-ci les rouvre, mais une
par une : un synopsis d'au moins 60 mots DANS LA LANGUE SERVIE (un texte
anglais sous une interface française n'en est pas un) et au moins trois
sections au-delà du synopsis. Un seul prédicat, `is_rich`, lu par le `robots`
de la fiche ET par son sitemap : aucune URL annoncée n'est servie en noindex.
"""

import pytest
from animetix.models.catalog import MediaItem
from animetix.seo.media import is_rich, resolve_media
from django.core.cache import cache

LONG_FR = " ".join(["mot"] * 70)
LONG_EN = " ".join(["word"] * 70)


@pytest.fixture(autouse=True)
def _clear_cache():
    cache.clear()
    yield
    cache.clear()


def _work(external_id="30", **overrides):
    fields = dict(
        media_type="Anime",
        title="Shin Seiki Evangelion",
        synopsis_fr=LONG_FR,
        synopsis_en=LONG_EN,
        release_year=1995,
        rating=83.0,
        popularity=480863,
        metadata={
            "genres": ["Mecha"],
            "studios": ["Gainax"],
            "tags": ["Coming of Age", "Philosophy"],
            "neighbours": [{"id": "9", "media_type": "Anime", "title": "RahXephon"}],
        },
    )
    fields.update(overrides)
    return MediaItem.objects.create(external_id=external_id, **fields)


@pytest.mark.django_db
def test_a_rich_work_is_rich_in_both_languages():
    item = _work()
    assert is_rich(item, "fr") and is_rich(item, "en")


@pytest.mark.django_db
def test_an_english_synopsis_does_not_make_the_french_page_rich():
    item = _work(synopsis_fr="")
    assert not is_rich(item, "fr")
    assert is_rich(item, "en")


@pytest.mark.django_db
def test_a_short_synopsis_is_not_rich():
    item = _work(synopsis_fr="Court.", synopsis_en="Short.")
    assert not is_rich(item, "fr") and not is_rich(item, "en")


@pytest.mark.django_db
def test_a_long_synopsis_alone_is_not_rich():
    item = _work(metadata={}, rating=None, popularity=0, release_year=None)
    assert not is_rich(item, "fr")


@pytest.mark.django_db
def test_people_are_never_rich():
    item = _work(media_type="Character")
    assert not is_rich(item, "fr")


@pytest.mark.django_db
def test_the_flag_indexes_a_rich_page_and_only_in_its_rich_language(settings):
    settings.MEDIA_PAGES_INDEXABLE = True
    _work(synopsis_fr="")

    assert resolve_media("/media/Anime/30/", "en").robots == "index,follow"
    assert resolve_media("/media/Anime/30/", "fr").robots == "noindex,follow"


@pytest.mark.django_db
def test_without_the_flag_even_a_rich_page_stays_out(settings):
    settings.MEDIA_PAGES_INDEXABLE = False
    _work()
    assert resolve_media("/media/Anime/30/", "fr").robots == "noindex,follow"


@pytest.mark.django_db
def test_the_sitemap_lists_only_works_rich_in_both_languages(client, settings):
    settings.MEDIA_PAGES_INDEXABLE = True
    _work("30")
    _work("31", synopsis_fr="")  # riche en anglais seulement
    _work("32", synopsis_fr="Court.", synopsis_en="Short.")  # mince

    body = client.get("/sitemap-anime.xml").content.decode()

    assert "/fr/media/Anime/30/" in body and "/en/media/Anime/30/" in body
    assert "/media/Anime/31/" not in body
    assert "/media/Anime/32/" not in body


@pytest.mark.django_db
def test_every_media_url_the_sitemap_announces_is_served_index(client, settings):
    """L'invariant qui compte : annoncer à Google une URL servie en noindex est
    le signal contradictoire qu'on s'interdit."""
    import re

    settings.MEDIA_PAGES_INDEXABLE = True
    _work("30")
    _work("31", synopsis_fr="")
    _work("32", synopsis_fr="Court.", synopsis_en="Short.")

    urls = re.findall(
        r"<loc>https://animetix\.xyz(/[^<]+)</loc>",
        client.get("/sitemap-anime.xml").content.decode(),
    )
    assert urls
    for path in urls:
        lang, rest = path[1:3], path[3:]
        assert resolve_media(rest, lang).robots == "index,follow", path


@pytest.mark.django_db
def test_richness_costs_no_query_so_the_sitemap_stays_fast(django_assert_num_queries):
    """Mesuré sur la candidate le 2026-09-25 : `sitemap-anime.xml` a mis 210 s
    et n'a rendu aucune fiche — `is_rich` relançait la requête des personnages
    (un balayage JSON sans index sur 35 000 lignes, ~0,17 s) pour chacune des
    600 fiches et dans chaque langue. La richesse se lit sur l'objet seul :
    synopsis de la langue, fiche technique, thèmes, voisins."""
    item = _work()
    with django_assert_num_queries(0):
        assert is_rich(item, "fr") and is_rich(item, "en")


@pytest.mark.django_db
def test_a_work_without_neighbours_is_not_rich():
    item = _work(metadata={"genres": ["Mecha"], "tags": ["Coming of Age"]})
    assert not is_rich(item, "fr")


@pytest.mark.django_db
def test_the_media_sitemap_query_count_does_not_grow_with_the_catalogue(
    client, settings, django_assert_max_num_queries
):
    settings.MEDIA_PAGES_INDEXABLE = True
    for i in range(30):
        _work(str(100 + i), popularity=i)

    with django_assert_max_num_queries(6):
        body = client.get("/sitemap-anime.xml").content.decode()

    assert body.count("<loc>https://animetix.xyz/fr/media/Anime/") == 30
