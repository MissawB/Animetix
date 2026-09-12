"""Rendu serveur du ``<body>``.

Avant ce module, toute page du site servait ``<body><div id="root"></div></body>``
et un robot sans JavaScript lisait zéro mot — le motif du refus AdSense du
06/09/2026. Ces tests tiennent le correctif ET sa limite : le bloc rendu doit
rester un pré-rendu fidèle de la page, jamais un contenu réservé aux robots.
"""

import copy
import re

import pytest
from animetix.seo.body import inject_body, render_body
from animetix.seo.metadata import PageMetadata
from django.core.cache import cache

SHELL = (
    '<!DOCTYPE html>\n<html lang="fr">\n  <head>\n    <title>Animetix</title>\n'
    '  </head>\n  <body>\n    <div id="root"></div>\n  </body>\n</html>'
)

TAGS = re.compile(r"<[^>]+>")


def _texte_visible(document: str) -> str:
    """Le texte que lit un robot : balises retirées, espaces normalisés."""
    corps = document[document.index("<body") :]
    return re.sub(r"\s+", " ", TAGS.sub(" ", corps)).strip()


@pytest.fixture(autouse=True)
def _clear_caches():
    from animetix.seo.table import clear_locale_caches

    cache.clear()
    clear_locale_caches()
    yield
    cache.clear()
    clear_locale_caches()


@pytest.fixture
def spa_shell(tmp_path, settings):
    (tmp_path / "index.html").write_text(SHELL, encoding="utf-8")
    templates = copy.deepcopy(settings.TEMPLATES)
    templates[0]["DIRS"] = [str(tmp_path)]
    settings.TEMPLATES = templates


def _meta(**kwargs):
    base = dict(
        title="Explorer le catalogue — Animetix",
        description="Des milliers d'animes et de mangas, reliés par un graphe.",
        canonical="https://animetix.xyz/fr/explore/",
        alternates={},
    )
    base.update(kwargs)
    return PageMetadata(**base)


# --- Le correctif -----------------------------------------------------------


@pytest.mark.django_db
def test_le_corps_servi_n_est_plus_vide(client, spa_shell):
    """Le test qui porte tout le reste : avant, cette page rendait 0 caractère."""
    document = client.get("/fr/explore/").content.decode()

    assert '<div id="root"></div>' not in document
    assert len(_texte_visible(document)) > 200


@pytest.mark.django_db
def test_le_contenu_est_dans_le_conteneur_que_react_remplace(client, spa_shell):
    """React monte avec `createRoot`, qui VIDE le conteneur. Rendre le bloc à
    l'intérieur de `#root` garantit qu'il est remplacé et jamais dupliqué ;
    l'écrire à côté laisserait deux exemplaires du titre sur la page montée."""
    document = client.get("/fr/explore/").content.decode()

    debut = document.index('<div id="root">')
    fin = document.index("</div>", debut)
    assert document.index("<h1>", debut) < fin


def test_le_titre_perd_son_suffixe_de_marque():
    rendu = render_body(_meta(), "fr")

    assert "<h1>Explorer le catalogue</h1>" in rendu
    assert "<h1>Explorer le catalogue — Animetix</h1>" not in rendu


def test_la_description_est_rendue_en_paragraphe():
    assert (
        "<p>Des milliers d&#x27;animes et de mangas, reliés par un graphe.</p>"
        in render_body(_meta(), "fr")
    )


def test_la_navigation_porte_le_prefixe_de_langue():
    rendu = render_body(_meta(), "en")

    assert 'href="/en/explore/"' in rendu
    assert 'href="/fr/explore/"' not in rendu


def test_la_navigation_donne_des_liens_a_suivre():
    """Sans JavaScript, un site sans lien interne est un cul-de-sac : le robot
    atteint la page et n'en sort pas."""
    liens = re.findall(r'<a href="([^"]+)"', render_body(_meta(), "fr"))

    assert len(liens) >= 5
    assert "/fr/" in liens


# --- La limite : pré-rendu, pas cloaking ------------------------------------


def test_rien_n_est_masque_au_visiteur():
    """La règle qui sépare le pré-rendu du cloaking. Servir ce bloc au robot en
    le cachant à l'œil ferait basculer le procédé du bon côté au mauvais — et
    coûterait bien plus qu'un refus pour contenu pauvre."""
    rendu = render_body(_meta(), "fr").lower()

    for interdit in (
        "display:none",
        "display: none",
        "visibility:hidden",
        "visibility: hidden",
        "aria-hidden",
        "hidden",
        "opacity:0",
        "text-indent:-",
        "<noscript",
    ):
        assert interdit not in rendu, interdit


def test_aucun_texte_n_est_invente_pour_une_page_sans_redaction():
    """Une page sans sections rédigées rend son titre, sa description et la
    navigation — rien de plus. Un paragraphe de repli générique remplirait le
    site de texte de machine, c'est-à-dire le reproche qu'on cherche à lever."""
    rendu = render_body(_meta(), "fr")

    assert "<section>" not in rendu


def test_le_html_hostile_est_echappe():
    rendu = render_body(_meta(title="<script>alert(1)</script>"), "fr")

    assert "<script>" not in rendu
    assert "&lt;script&gt;" in rendu


# --- Contenu éditorial : la table de locale ---------------------------------


@pytest.mark.django_db
def test_une_page_declaree_rend_le_texte_que_la_page_affiche(client, spa_shell):
    """`/about/` compose ses sections depuis `legal.about.*` — les clés que le
    composant React affiche lui-même. Le texte servi au robot EST celui de la
    page, par construction et non par vigilance."""
    from animetix.seo.content import translate
    from django.utils.html import escape

    document = client.get("/fr/about/").content.decode()

    # `escape` et non le texte brut : ces copies contiennent des apostrophes, que
    # le rendu échappe en `&#x27;`. Comparer la forme brute ferait échouer le test
    # sur l'échappement — c'est-à-dire sur la seule chose qui va bien.
    for cle in (
        "legal.about.title",
        "legal.about.verbs.play.body",
        "legal.about.money.body",
        "legal.about.data.body",
        "legal.about.author.body",
    ):
        texte = translate(cle, "fr")
        # Une clé absente rend `""`, et `"" in document` est toujours vrai : sans
        # cette garde le test resterait vert sur une page servie vide.
        assert texte, cle
        assert escape(texte) in document, cle


@pytest.mark.django_db
def test_une_page_non_declaree_ne_rend_aucune_section(client, spa_shell):
    """Aucun repli composé : mieux vaut une page courte qu'un paragraphe de
    machine, qui serait précisément le reproche qu'on cherche à lever."""
    document = client.get("/fr/leaderboard/").content.decode()

    assert "<section>" not in document
    assert "<h1>" in document


# --- Contenu d'une fiche : la base ------------------------------------------


@pytest.fixture
def une_oeuvre(db):
    from animetix.models.catalog import MediaItem

    return MediaItem.objects.create(
        external_id="21",
        media_type="Anime",
        title="One Piece",
        synopsis_fr=(
            "Gol D. Roger, le roi des pirates, a caché son trésor. " * 8
        ).strip(),
        release_year=1999,
        metadata={"genres": ["Aventure", "Action"]},
    )


@pytest.mark.django_db
def test_une_fiche_rend_son_synopsis_entier_pas_l_extrait_de_155_signes(
    client, spa_shell, une_oeuvre
):
    """La `<meta name="description">` est coupée à 155 caractères pour tenir dans
    un extrait de résultat. Servir cette coupe comme contenu de page rendrait la
    fiche aussi pauvre qu'avant."""
    document = client.get("/fr/media/Anime/21/").content.decode()

    assert une_oeuvre.synopsis_fr in document
    assert len(_texte_visible(document)) > len(une_oeuvre.synopsis_fr)


@pytest.mark.django_db
def test_une_fiche_rend_ses_donnees_affichees(client, spa_shell, une_oeuvre):
    document = client.get("/fr/media/Anime/21/").content.decode()

    assert "<h1>One Piece</h1>" in document
    assert "1999" in document
    assert "Aventure, Action" in document


# --- Robustesse : jamais de page blanche ------------------------------------


def test_une_coquille_sans_conteneur_racine_part_inchangee():
    coquille = "<html><body><p>pas de racine</p></body></html>"

    assert inject_body(coquille, _meta(), "fr") == coquille


def test_un_echec_de_rendu_ne_coute_jamais_la_page(monkeypatch):
    monkeypatch.setattr(
        "animetix.seo.body.render_body",
        lambda meta, lang: (_ for _ in ()).throw(RuntimeError("boom")),
    )

    assert inject_body(SHELL, _meta(), "fr") == SHELL


@pytest.mark.django_db
def test_les_metadonnees_du_head_survivent_a_l_ajout_du_corps(client, spa_shell):
    """Les deux passes sont indépendantes : le corps ne doit rien emporter."""
    document = client.get("/fr/explore/").content.decode()

    assert document.count("<title") == 1
    assert 'rel="canonical"' in document
    assert 'property="og:title"' in document
