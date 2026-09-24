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


# --- Parité avec la fiche React (refus AdSense du 2026-09-24) --------------
#
# La page montre un colophon (note, année, studio, auteur, popularité) et les
# personnages ; le robot ne recevait que synopsis, type, année et genres. Le
# pré-rendu reprend ce que la page affiche, et rien d'autre.


def _section(meta, heading):
    return next((s for s in meta.sections if s.get("heading") == heading), None)


def test_the_colophon_facts_are_prerendered_as_the_page_shows_them(work):
    work.metadata = {"genres": ["Action"], "studios": ["Toei", "Toei"]}
    work.save()

    facts = _section(resolve_media("/media/Anime/21/", "fr"), "Fiche technique")

    assert "Note : 87.0 / 100" in facts["items"]
    assert "Studio : Toei" in facts["items"]  # le premier, dédoublonné
    assert "Popularité : 1\u202f200" in facts["items"]  # toLocaleString('fr-FR')


def test_the_main_characters_are_prerendered_in_popularity_order(work):
    for name, pop in (("Usopp", 10), ("Luffy", 30), ("Zoro", 20)):
        MediaItem.objects.create(
            external_id=f"c-{name}",
            media_type="Character",
            title=name,
            popularity=pop,
            metadata={"origin": "One Piece"},
        )

    section = _section(resolve_media("/media/Anime/21/", "fr"), "Personnages")

    assert section["items"] == ["Luffy", "Zoro", "Usopp"]


def test_the_characters_section_is_absent_when_none_is_known(work):
    assert _section(resolve_media("/media/Anime/21/", "fr"), "Personnages") is None


def test_the_prerender_and_the_api_list_the_same_characters(work, client):
    """Une seule requête pour les deux : la vue et le pré-rendu ne peuvent pas
    diverger sur QUI est affiché."""
    for i in range(25):
        MediaItem.objects.create(
            external_id=f"c{i}",
            media_type="Character",
            title=f"Perso {i:02d}",
            popularity=i,
            metadata={"origin": "One Piece"},
        )

    api = client.get("/api/v1/media/Anime/21/characters/").json()
    section = _section(resolve_media("/media/Anime/21/", "fr"), "Personnages")

    assert section["items"] == [c["name"] for c in api["characters"]]


# --- Étape B : Thèmes et « Proches selon Animetix » ------------------------


def test_the_themes_are_the_first_ten_tags_in_anilist_rank_order(work):
    tags = [f"Tag {i}" for i in range(14)]
    work.metadata = {"tags": tags}
    work.save()

    section = _section(resolve_media("/media/Anime/21/", "fr"), "Thèmes")

    assert section["items"] == tags[:10]


def test_the_neighbours_computed_by_animetix_are_prerendered(work):
    work.metadata = {
        "neighbours": [
            {"id": "5", "media_type": "Anime", "title": "Naruto"},
            {"id": "6", "media_type": "Anime", "title": "Bleach"},
        ]
    }
    work.save()

    fr = _section(resolve_media("/media/Anime/21/", "fr"), "Proches selon Animetix")
    en = _section(resolve_media("/media/Anime/21/", "en"), "Close to it, by Animetix")

    assert fr["items"] == ["Naruto", "Bleach"]
    assert en["items"] == ["Naruto", "Bleach"]


def test_the_detail_api_serves_the_neighbours_the_page_shows(work, client):
    work.metadata = {
        "neighbours": [{"id": "5", "media_type": "Anime", "title": "Naruto"}]
    }
    work.save()

    data = client.get("/api/v1/media/Anime/21/").json()

    assert data["neighbours"] == [{"id": "5", "media_type": "Anime", "title": "Naruto"}]
