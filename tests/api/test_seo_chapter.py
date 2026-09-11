"""Titre d'onglet d'un chapitre de manga, rendu par le serveur.

Mesure du 2026-09-11 en production : `/fr/media/manga/<id>/<n>/` servait
`<title>Manga — Animetix</title>` — le repli de section, identique pour tous
les chapitres de tous les mangas. `MEDIA_PATH_RE` ne connaissait que deux
segments, la route du lecteur en a trois. Or `mediaId` est un identifiant du
CATALOGUE (le lecteur charge `/api/v1/media/Manga/<id>/`) : le serveur peut
nommer le manga sans toucher a Suwayomi.
"""

import pytest
from animetix.models.catalog import MediaItem
from animetix.seo.media import resolve_media
from animetix.seo.resolver import resolve


@pytest.fixture(autouse=True)
def _clear_seo_cache():
    from django.core.cache import cache

    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def manga(db):
    return MediaItem.objects.create(
        external_id="21",
        media_type="Manga",
        title="Berserk",
        title_english="Berserk",
        synopsis_fr="Guts, le <b>Guerrier Noir</b>, traque les Apotres.",
        synopsis_en="Guts, the <b>Black Swordsman</b>, hunts the Apostles.",
        image_url="https://cdn.example.org/berserk.jpg",
        release_year=1989,
        metadata={},
    )


def test_le_titre_nomme_le_manga_et_le_chapitre(manga):
    meta = resolve_media("/media/manga/21/12/", "fr")
    assert meta.title == "Berserk — Chapitre 12 — Animetix"
    assert meta.canonical.endswith("/fr/media/manga/21/12/")
    assert "Guerrier Noir" in meta.description
    assert "<b>" not in meta.description


def test_le_libelle_suit_la_langue(manga):
    assert (
        resolve_media("/media/manga/21/12/", "en").title
        == "Berserk — Chapter 12 — Animetix"
    )


def test_un_numero_decimal_est_un_chapitre(manga):
    # Les chapitres bonus (12.5) existent ; les refuser rendrait le repli.
    assert "Chapitre 12.5" in resolve_media("/media/manga/21/12.5/", "fr").title


def test_un_manga_inconnu_rend_le_repli(db):
    assert resolve_media("/media/manga/999999/1/", "fr") is None


def test_un_chapitre_n_est_jamais_indexe_meme_si_les_fiches_le_sont(manga, monkeypatch):
    """Des scans tiers : on ne les indexe pas, quel que soit
    MEDIA_PAGES_INDEXABLE. `follow` reste, pour que les liens irriguent le
    crawl des fiches, elles indexables."""
    import animetix.sitemaps as sitemaps

    monkeypatch.setattr(sitemaps, "media_pages_indexable", lambda: True)
    assert resolve_media("/media/manga/21/12/", "fr").robots == "noindex,follow"


def test_la_fiche_du_manga_reste_servie_par_le_motif_a_deux_segments(manga):
    # Le nouveau motif ne doit pas capturer la fiche.
    assert resolve_media("/media/Manga/21/", "fr").title == "Berserk — Animetix"


def test_le_resolveur_complet_sert_le_titre_du_chapitre(manga):
    assert (
        resolve("/fr/media/manga/21/12/", "fr").title
        == "Berserk — Chapitre 12 — Animetix"
    )
