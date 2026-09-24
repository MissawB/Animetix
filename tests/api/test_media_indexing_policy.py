"""Politique d'indexation des fiches d'œuvres.

Contexte : AdSense a refusé le site le 06/09/2026 pour « contenu à faible valeur
informative ». Le sitemap proposait alors 12 000 URLs de fiches dont le seul texte
est un synopsis repris d'une API tierce. Ces tests tiennent la décision prise en
réponse — les fiches sortent de l'index tant qu'elles n'ont pas de valeur
ajoutée propre — et, surtout, sa COHÉRENCE : un site qui déclare au sitemap des
URLs qu'il sert en `noindex` s'envoie à lui-même un signal contradictoire.
"""

import copy

import pytest
from animetix.sitemaps import MEDIA_SECTIONS, get_sitemaps
from django.core.cache import cache

SHELL = (
    '<!DOCTYPE html>\n<html lang="fr">\n  <head>\n    <title>Animetix</title>\n'
    '  </head>\n  <body><div id="root"></div></body>\n</html>'
)


@pytest.fixture(autouse=True)
def _clear_seo_cache():
    """`resolve_media` met ses `PageMetadata` en cache une heure, et le cache
    LocMem est partagé par le processus pytest."""
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def spa_shell(tmp_path, settings):
    """`TEMPLATES[0]["DIRS"]` pointe sur `frontend/dist`, un artefact de build
    absent de tout checkout frais. Sans cette fixture, `spa_view` lève
    `TemplateDoesNotExist` — un échec d'environnement pris pour un échec de code."""
    (tmp_path / "index.html").write_text(SHELL, encoding="utf-8")
    templates = copy.deepcopy(settings.TEMPLATES)
    templates[0]["DIRS"] = [str(tmp_path)]
    settings.TEMPLATES = templates


@pytest.fixture
def une_oeuvre(db):
    from animetix.models.catalog import MediaItem

    return MediaItem.objects.create(
        external_id="21",
        media_type="Anime",
        title="One Piece",
        synopsis_fr="Un équipage de pirates parcourt Grand Line.",
        image_url="https://cdn.example.org/onepiece.jpg",
    )


@pytest.fixture
def une_oeuvre_riche(db):
    """Depuis le refus du 2026-09-24, le drapeau n'ouvre que les fiches riches
    (`seo.media.is_rich`) : 60 mots de synopsis dans la langue, trois sections."""
    from animetix.models.catalog import MediaItem

    return MediaItem.objects.create(
        external_id="21",
        media_type="Anime",
        title="One Piece",
        synopsis_fr=" ".join(["mot"] * 70),
        synopsis_en=" ".join(["word"] * 70),
        image_url="https://cdn.example.org/onepiece.jpg",
        metadata={
            "tags": ["Adventure"],
            "neighbours": [{"id": "9", "media_type": "Anime", "title": "Naruto"}],
        },
    )


# --- Le défaut, c'est-à-dire le correctif ----------------------------------


@pytest.mark.django_db
def test_par_defaut_une_fiche_est_servie_noindex(client, spa_shell, une_oeuvre):
    body = client.get("/fr/media/Anime/21/").content.decode()
    assert 'name="robots" content="noindex,follow"' in body


@pytest.mark.django_db
def test_par_defaut_le_sitemap_ne_propose_aucune_fiche(client):
    index = client.get("/sitemap.xml").content.decode()
    for section in MEDIA_SECTIONS:
        assert f"sitemap-{section}.xml" not in index


@pytest.mark.django_db
def test_un_sitemap_retire_repond_410_sans_redirection(client):
    """410, et surtout PAS de redirection.

    Mesuré avant le correctif : la vue Django levait un 404, `LocaleMiddleware`
    le réécrivait en 302 vers `/fr/sitemap-anime.xml`, et le catch-all SPA
    répondait 200 en `text/html` (titre « Sitemap Anime.xml — Animetix »).
    Search Console aurait donc lu « sitemap au format HTML » — une erreur de
    lecture — au lieu de « supprimé », et n'aurait jamais retiré les 12 000
    URLs de fiches de son index. C'est le contraire du but recherché.
    """
    reponse = client.get("/sitemap-anime.xml")
    assert reponse.status_code == 410
    assert "Location" not in reponse
    assert reponse["Content-Type"].startswith("text/plain")


@pytest.mark.django_db
def test_les_trois_sections_de_fiches_sont_retirees_ensemble(client):
    for section in MEDIA_SECTIONS:
        assert client.get(f"/sitemap-{section}.xml").status_code == 410


@pytest.mark.django_db
def test_les_pages_statiques_restent_proposees(client):
    index = client.get("/sitemap.xml").content.decode()
    assert "sitemap-static.xml" in index
    statiques = client.get("/sitemap-static.xml").content.decode()
    assert "https://animetix.xyz/fr/" in statiques


# --- Le drapeau reste un drapeau -------------------------------------------


@pytest.mark.django_db
def test_le_drapeau_rend_les_fiches_a_l_index(
    client, spa_shell, une_oeuvre_riche, settings
):
    settings.MEDIA_PAGES_INDEXABLE = True
    body = client.get("/fr/media/Anime/21/").content.decode()
    assert 'name="robots" content="index,follow"' in body
    assert "sitemap-anime.xml" in client.get("/sitemap.xml").content.decode()


@pytest.mark.django_db
def test_le_reglage_est_lu_a_chaque_requete_pas_a_l_import(client, settings):
    """`urls.py` capture `SITEMAPS` une seule fois, à l'import. Si cet objet
    figeait la valeur du réglage, basculer le drapeau n'aurait aucun effet et
    tous les tests ci-dessus passeraient au vert sans rien vérifier."""
    assert "anime" not in get_sitemaps()
    settings.MEDIA_PAGES_INDEXABLE = True
    assert "anime" in get_sitemaps()
    assert "sitemap-anime.xml" in client.get("/sitemap.xml").content.decode()


@pytest.mark.django_db
def test_basculer_le_drapeau_ne_depend_pas_de_l_expiration_du_cache(
    client, spa_shell, une_oeuvre_riche, settings
):
    """Le `robots` est posé APRÈS le cache. Sans ça, la première réponse mise en
    cache figerait la politique pour une heure — et en Redis partagé, la
    servirait à l'envers pendant tout ce temps."""
    premier = client.get("/fr/media/Anime/21/").content.decode()
    assert 'content="noindex,follow"' in premier

    settings.MEDIA_PAGES_INDEXABLE = True
    second = client.get("/fr/media/Anime/21/").content.decode()
    assert 'content="index,follow"' in second
    # La fiche est bien servie depuis le cache : son contenu, lui, n'a pas bougé.
    assert "One Piece — Animetix" in second


# --- La garde de cohérence --------------------------------------------------


@pytest.mark.django_db
@pytest.mark.parametrize("indexable", [False, True])
def test_aucune_section_publiee_ne_sert_du_noindex(
    client, spa_shell, une_oeuvre, settings, indexable
):
    """La garde qui compte, et la seule qui vaille dans les deux positions du
    drapeau : toute URL de fiche annoncée au sitemap DOIT être servie
    `index`. Déclarer une URL noindex à Google est le signal de qualité
    contradictoire qui a coûté la validation AdSense."""
    settings.MEDIA_PAGES_INDEXABLE = indexable
    publiees = set(get_sitemaps())
    annoncee = bool(publiees & set(MEDIA_SECTIONS)) and (
        "/fr/media/Anime/21/" in client.get("/sitemap-anime.xml").content.decode()
    )

    reponse = client.get("/fr/media/Anime/21/").content.decode()
    servie_en_index = 'name="robots" content="index,follow"' in reponse

    # Fiche mince : ni annoncée ni indexée, drapeau ou pas (étape C du
    # 2026-09-24 — le drapeau n'ouvre plus que les fiches riches).
    assert servie_en_index == annoncee
