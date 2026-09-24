"""Sitemap XML — routage, domaine canonique, contenu, et garde anti-dérive.

Le test le plus important est le premier : la route doit répondre **200**. Placée
par erreur dans ``i18n_patterns``, elle répondrait 302 vers ``/fr/sitemap.xml``,
ce qu'un robot lit comme « pas de sitemap » — panne totale, aucun symptôme.
"""

import re
from pathlib import Path

import pytest
from animetix.models import MediaItem
from animetix.sitemaps import EXCLUDED_PATHS, EXCLUDED_PREFIXES, STATIC_PATHS
from django.core.cache import cache
from django.test import override_settings

ROUTES_DIR = (
    Path(__file__).resolve().parents[2] / "frontend" / "src" / "features"
).resolve()


@pytest.fixture(autouse=True)
def _clear_sitemap_cache():
    """Les vues sont enveloppées dans cache_page : sans purge, un test lit la
    réponse fabriquée par le précédent (donc avec ses fixtures à lui)."""
    cache.clear()
    yield
    cache.clear()


# Une fiche RICHE (étape C, refus AdSense du 2026-09-24) : synopsis de 60 mots
# et plus dans les deux langues, et trois sections au-delà du synopsis.
_RICH = dict(
    synopsis_fr=" ".join(["mot"] * 70),
    synopsis_en=" ".join(["word"] * 70),
    metadata={
        "tags": ["Drama"],
        "neighbours": [{"id": "x", "media_type": "Anime", "title": "X"}],
    },
)


def _locs(body: str) -> list[str]:
    return re.findall(r"<loc>([^<]+)</loc>", body)


# --- Routage ---------------------------------------------------------------


@pytest.mark.django_db
def test_sitemap_index_answers_200_and_not_a_locale_redirect(client):
    response = client.get("/sitemap.xml")

    assert response.status_code == 200, (
        "302 ici = la route est tombée dans i18n_patterns et le catch-all SPA "
        "la renvoie vers /fr/sitemap.xml"
    )
    assert response["Content-Type"].startswith("application/xml")


@pytest.mark.django_db
def test_index_lists_only_the_published_sections(client):
    """Par défaut les fiches sont hors index (``MEDIA_PAGES_INDEXABLE=False``),
    donc l'index n'annonce que la section statique. La politique elle-même et sa
    justification sont tenues par ``test_media_indexing_policy.py``."""
    body = client.get("/sitemap.xml").content.decode()

    assert sorted(_locs(body)) == ["https://animetix.xyz/sitemap-static.xml"]


@pytest.mark.django_db
@override_settings(MEDIA_PAGES_INDEXABLE=True)
def test_index_lists_every_section_when_media_is_indexable(client):
    body = client.get("/sitemap.xml").content.decode()

    assert sorted(_locs(body)) == [
        "https://animetix.xyz/sitemap-anime.xml",
        "https://animetix.xyz/sitemap-manga.xml",
        "https://animetix.xyz/sitemap-movie.xml",
        "https://animetix.xyz/sitemap-static.xml",
    ]


@pytest.mark.django_db
@override_settings(MEDIA_PAGES_INDEXABLE=True)
def test_every_section_answers_200(client):
    for section in ("static", "anime", "manga", "movie"):
        cache.clear()
        assert client.get(f"/sitemap-{section}.xml").status_code == 200, section


# --- Domaine canonique -----------------------------------------------------


@pytest.mark.django_db
def test_urls_carry_the_canonical_domain_not_the_django_default(client):
    """La migration 0063 aligne django_site sur SITE_DOMAIN.

    Sans elle, get_current_site() rend example.com et Google rejette le fichier
    entier — 200 OK, XML valide, zéro indexation.
    """
    body = client.get("/sitemap-static.xml").content.decode()
    urls = _locs(body)

    assert urls
    assert all(u.startswith("https://animetix.xyz/") for u in urls)
    assert "example.com" not in body


# --- Section statique ------------------------------------------------------


@pytest.mark.django_db
def test_static_section_serves_both_locales_with_alternates(client):
    body = client.get("/sitemap-static.xml").content.decode()
    urls = _locs(body)

    assert "https://animetix.xyz/fr/about/" in urls
    assert "https://animetix.xyz/en/about/" in urls
    assert 'hreflang="en"' in body
    assert 'hreflang="x-default"' in body


@pytest.mark.django_db
def test_static_section_declares_every_path_in_both_locales(client):
    urls = _locs(client.get("/sitemap-static.xml").content.decode())

    assert len(urls) == 2 * len(STATIC_PATHS)


@pytest.mark.django_db
def test_static_section_excludes_consoles_and_session_routes(client):
    body = client.get("/sitemap-static.xml").content.decode()

    for forbidden in ("/admin/", "/dev/", "/error/", "/auth/", ":roomCode", "/play/"):
        assert forbidden not in body, forbidden


# --- Sections catalogue ----------------------------------------------------


@pytest.mark.django_db
def test_media_section_is_ordered_by_popularity_and_capped():
    from django.test import Client

    for i in range(5):
        MediaItem.objects.create(
            external_id=f"a{i}",
            media_type="Anime",
            title=f"Anime {i}",
            popularity=float(i),
            **_RICH,
        )
    MediaItem.objects.create(
        external_id="m1", media_type="Manga", title="Manga", popularity=99.0, **_RICH
    )

    with override_settings(SITEMAP_MEDIA_LIMIT=3, MEDIA_PAGES_INDEXABLE=True):
        urls = _locs(Client().get("/sitemap-anime.xml").content.decode())

    # 3 œuvres × 2 langues, les plus populaires d'abord, aucun manga.
    # (Django alterne fr/en œuvre par œuvre, d'où le filtre plutôt qu'un urls[:3].)
    assert len(urls) == 6
    assert [u for u in urls if "/fr/" in u] == [
        "https://animetix.xyz/fr/media/Anime/a4/",
        "https://animetix.xyz/fr/media/Anime/a3/",
        "https://animetix.xyz/fr/media/Anime/a2/",
    ]
    assert "/media/Manga/" not in "".join(urls)


@pytest.mark.django_db
@override_settings(MEDIA_PAGES_INDEXABLE=True)
def test_media_section_publishes_lastmod(client):
    MediaItem.objects.create(
        external_id="a1", media_type="Anime", title="A", popularity=1.0, **_RICH
    )

    body = client.get("/sitemap-anime.xml").content.decode()

    assert "<lastmod>" in body


@pytest.mark.django_db
@override_settings(MEDIA_PAGES_INDEXABLE=True)
def test_empty_catalog_still_answers_200(client):
    """Un déploiement dont la base catalogue n'est pas encore peuplée ne doit pas
    servir une 500 aux robots."""
    assert client.get("/sitemap-movie.xml").status_code == 200


# --- Garde anti-dérive -----------------------------------------------------


def _declared_react_routes() -> set[str]:
    """Chemins littéraux déclarés par le routeur React.

    Les routes paramétrées (``:id``) sont ignorées : elles ne peuvent pas être
    énumérées sans requêter la base, et le catalogue a ses propres sections.
    """
    paths: set[str] = set()
    for route_file in ROUTES_DIR.glob("*/routes/*.tsx"):
        for match in re.finditer(
            r'<Route\s+path="([^"]+)"', route_file.read_text(encoding="utf-8")
        ):
            path = match.group(1)
            if ":" in path or path == "*":
                continue
            paths.add(path)
    return paths


def test_route_files_are_where_the_guard_expects_them():
    """Sans cette vérification, un déplacement de dossier rendrait la garde
    ci-dessous vacuously verte (zéro fichier lu, zéro route manquante)."""
    assert ROUTES_DIR.is_dir()
    assert len(_declared_react_routes()) > 100


def test_no_public_route_is_silently_absent_from_the_sitemap():
    """Toute route publique nouvelle doit atterrir dans STATIC_PATHS ou dans
    EXCLUDED_PATHS *avec sa raison*. C'est le seul mécanisme qui empêche la liste
    Python de se périmer à la prochaine page ajoutée."""
    from animetix.sitemaps import PUBLIC_PATHS

    declared = set(PUBLIC_PATHS) | set(EXCLUDED_PATHS)
    unclassified = sorted(
        path
        for path in _declared_react_routes() - declared
        if not any(path.startswith(prefix) for prefix in EXCLUDED_PREFIXES)
    )

    assert not unclassified, (
        "routes React ni déclarées ni exclues — ajouter chacune à STATIC_PATHS "
        f"ou à EXCLUDED_PATHS (avec sa raison) dans animetix/sitemaps.py : {unclassified}"
    )


def test_sitemap_lists_no_route_the_router_does_not_serve():
    """L'inverse : une entrée qui ne correspond à aucune route servirait un 404
    aux robots. ``/`` est déclarée par AppRouter lui-même, hors dossier routes."""
    routed = _declared_react_routes() | {"/"}
    from animetix.sitemaps import PUBLIC_PATHS

    dangling = sorted(set(PUBLIC_PATHS) - routed)

    assert not dangling, dangling


def test_no_path_is_both_declared_and_excluded():
    from animetix.sitemaps import PUBLIC_PATHS

    overlap = sorted(set(PUBLIC_PATHS) & set(EXCLUDED_PATHS))

    assert not overlap, overlap


# --- Indexable = a un corps rendu côté serveur ------------------------------
#
# Refus AdSense du 2026-09-24, « contenu à faible valeur informative ». Mesuré
# le même jour en Googlebot sur les 71 URL /fr/ du sitemap : médiane 74 mots,
# 55 pages sous 100, presque toutes le même gabarit de 69 mots (« <Nom>
# Animetix explore l'animation japonaise par le jeu… ») pour un outil qui
# exige un compte. On les soumettait à l'index. Désormais une page n'est
# indexable — donc au sitemap et en `index,follow` — que si elle a un corps
# serveur déclaré dans `seo/content.py`. Y revenir = y déclarer son contenu.


def test_every_indexable_page_has_a_server_rendered_body():
    from animetix.seo.content import PAGE_CONTENT

    bare = sorted(p for p in STATIC_PATHS if p not in PAGE_CONTENT)
    assert not bare, f"pages indexables sans corps serveur : {bare}"


@pytest.mark.django_db
def test_a_public_page_without_a_body_leaves_the_sitemap(client):
    from animetix.seo.content import PAGE_CONTENT
    from animetix.sitemaps import PUBLIC_PATHS

    assert "/forge/" in PUBLIC_PATHS and "/forge/" not in PAGE_CONTENT
    body = client.get("/sitemap-static.xml").content.decode()
    assert "/fr/forge/" not in body
    assert "/fr/about/" in body


def test_a_public_page_without_a_body_is_served_noindex_as_itself():
    from animetix.seo.resolver import resolve

    meta = resolve("/fr/forge/", "fr")
    assert meta.robots == "noindex,follow"
    assert meta.canonical.endswith("/fr/forge/")


def test_a_bodyless_page_shaped_like_a_media_url_is_still_not_a_media_page():
    """`/media/manga/library/` a la forme d'une fiche : le résolveur la classe
    comme page publique AVANT le motif de fiche, même hors de l'index — la
    base n'est jamais interrogée pour un media_type « manga »."""
    from unittest.mock import patch

    from animetix.seo import resolver

    with patch.object(resolver, "resolve_media", side_effect=AssertionError):
        meta = resolver.resolve("/fr/media/manga/library/", "fr")
    assert meta.robots == "noindex,follow"
