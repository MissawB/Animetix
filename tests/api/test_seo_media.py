import json

import pytest
from animetix.models.catalog import MediaItem
from animetix.seo.media import clean_synopsis, resolve_media


@pytest.fixture(autouse=True)
def _clear_seo_cache():
    """Le cache LocMem est partagé par le processus pytest : sans ce vidage,
    une PageMetadata mise en cache par un test est servie à un autre, sur une
    base réinitialisée entre-temps."""
    from django.core.cache import cache

    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def work(db):
    return MediaItem.objects.create(
        external_id="21",
        media_type="Anime",
        title="One Piece",
        title_english="One Piece",
        synopsis_fr="Gol D. Roger était connu comme le <b>Roi des Pirates</b>.",
        synopsis_en="Gol D. Roger was known as the <b>Pirate King</b>.",
        image_url="https://cdn.example.org/onepiece.jpg",
        release_year=1999,
        rating=87.0,
        popularity=1200.0,
        metadata={"genres": ["Action", "Adventure"]},
    )


def test_a_path_that_is_not_a_media_page_returns_none():
    assert resolve_media("/explore/", "fr") is None


def test_a_missing_work_returns_none_rather_than_raising(db):
    assert resolve_media("/media/Anime/999999/", "fr") is None


def test_the_title_and_synopsis_follow_the_requested_language(work):
    assert "Roi des Pirates" in resolve_media("/media/Anime/21/", "fr").description
    assert "Pirate King" in resolve_media("/media/Anime/21/", "en").description


def test_html_is_stripped_from_the_synopsis(work):
    assert "<b>" not in resolve_media("/media/Anime/21/", "fr").description


def test_the_description_is_truncated_on_a_word_boundary():
    # "mot " * 100, limit=42 : text[:42] tombe au milieu du 11e mot ("...mot mo").
    # Une tranche brute rendrait donc "...mot mo…" ; seule une vraie recherche de
    # frontière de mot rend "...mot…" (mot entier, pas de fragment).
    cleaned = clean_synopsis("mot " * 100, limit=42)
    assert len(cleaned) <= 43  # 42 + le caractère de troncature
    assert cleaned.rstrip("…").endswith("mot")
    assert not cleaned.rstrip("…").endswith("mo")


def test_the_cover_becomes_the_share_image(work):
    assert (
        resolve_media("/media/Anime/21/", "fr").image
        == "https://cdn.example.org/onepiece.jpg"
    )


def test_the_canonical_keeps_the_capitalised_type_the_app_produces(work):
    meta = resolve_media("/media/Anime/21/", "fr")
    assert meta.canonical == "https://animetix.xyz/fr/media/Anime/21/"


@pytest.mark.parametrize(
    "media_type,expected",
    [("Anime", "TVSeries"), ("Movie", "Movie"), ("Manga", "Book")],
)
def test_each_media_type_maps_to_its_schema_org_type(db, media_type, expected):
    MediaItem.objects.create(external_id="7", media_type=media_type, title="X")
    meta = resolve_media(f"/media/{media_type}/7/", "fr")
    types = [block["@type"] for block in meta.jsonld]
    assert expected in types
    assert "BreadcrumbList" in types


def test_no_aggregate_rating_is_ever_emitted(work):
    # MediaItem n'a AUCUN compteur de votes : `popularity` compte des favoris.
    # Publier une note agrégée sans ratingCount fabriquerait une donnée.
    payload = json.dumps(resolve_media("/media/Anime/21/", "fr").jsonld)
    assert "aggregateRating" not in payload
    assert "ratingValue" not in payload


def test_the_resolution_is_cached_per_path_and_language(
    work, django_assert_num_queries
):
    resolve_media("/media/Anime/21/", "fr")
    with django_assert_num_queries(0):
        resolve_media("/media/Anime/21/", "fr")
