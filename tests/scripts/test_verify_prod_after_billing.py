"""Predicats du controle post-deploiement, testes sans toucher a la prod.

Le script `verify_prod_after_billing.py` parle a un site en ligne : son reseau
n'est pas testable ici. Ce qui l'est, et ce qui porte les defauts, ce sont les
predicats qui LISENT les reponses. Chaque test ci-dessous nomme la panne
silencieuse qu'il attrape.

Les trois pannes visees ont ceci en commun qu'elles rendent toutes **200 OK
avec un corps valide** : c'est precisement pour ca qu'un controle d'etat HTTP
ne suffit pas et qu'il faut lire le contenu.
"""

import importlib.util
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "verify" / "verify_prod_after_billing.py"


def _load():
    spec = importlib.util.spec_from_file_location("verify_prod_under_test", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# --- Le sitemap declare-t-il le bon domaine ? ------------------------------
#
# Si la migration 0063 n'est pas appliquee en prod, `django_site` porte encore
# `example.com`, `get_current_site()` le rend, et CHAQUE <loc> du sitemap sort
# sur ce domaine. Google rejette alors le fichier entier, sans que rien ne le
# signale : 200 OK, XML bien forme, zero indexation.

SITEMAP_SAIN = """<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <url><loc>https://animetix.xyz/fr/explore/</loc></url>
  <url><loc>https://animetix.xyz/en/explore/</loc></url>
</urlset>"""

SITEMAP_EXAMPLE_COM = """<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <url><loc>https://example.com/fr/explore/</loc></url>
</urlset>"""


def test_un_sitemap_sur_le_bon_domaine_ne_signale_aucun_hote_etranger():
    module = _load()
    assert module.foreign_sitemap_hosts(SITEMAP_SAIN, "animetix.xyz") == []


def test_la_migration_0063_manquante_se_voit_dans_les_loc_du_sitemap():
    module = _load()
    assert module.foreign_sitemap_hosts(SITEMAP_EXAMPLE_COM, "animetix.xyz") == [
        "example.com"
    ]


def test_un_sitemap_sans_aucun_loc_est_signale_comme_tel():
    # Un <urlset> vide passe le controle de marqueur existant : il faut le
    # distinguer d'un sitemap peuple, sinon "aucun hote etranger" devient vrai
    # par vacuite.
    module = _load()
    assert module.foreign_sitemap_hosts("<urlset></urlset>", "animetix.xyz") is None


# --- L'image de partage est-elle une image ? -------------------------------
#
# Tous les *.png sont en Git LFS et le job de deploiement checkout SANS LFS.
# Un fichier reste alors un pointeur texte de ~130 octets, servi en image/png :
# la carte de partage perd sa vignette, et la requete repond 200.

PNG_MAGIC = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
POINTEUR_LFS = b"version https://git-lfs.github.com/spec/v1\noid sha256:abc\n"


def test_une_vraie_image_png_est_reconnue():
    module = _load()
    assert module.image_verdict(PNG_MAGIC) == "png"


def test_un_pointeur_lfs_est_nomme_comme_tel_et_pas_juste_refuse():
    # Le distinguer d'un octet-stream quelconque : c'est le diagnostic qui
    # oriente vers .gitattributes plutot que vers le build.
    module = _load()
    assert module.image_verdict(POINTEUR_LFS) == "lfs-pointer"


def test_un_contenu_qui_n_est_ni_png_ni_pointeur_est_inconnu():
    module = _load()
    assert module.image_verdict(b"<!DOCTYPE html><html>404") == "unknown"


# --- La table de locales a-t-elle ete lue ? --------------------------------
#
# Si le fichier de locales est illisible (SEO_LOCALES_DIR errone dans une
# revision Cloud Run), la table est vide : les 32 copies redigees ET le repli
# disparaissent, et chaque page sert content="" en 200 OK, HTML valide.
# Une description ABSENTE et une description VIDE sont deux pannes distinctes.

PAGE_AVEC_DESCRIPTION = (
    "<head><title>Explorer</title>"
    '<meta name="description" content="Parcourez des milliers d\'oeuvres.">'
    '<link rel="canonical" href="https://animetix.xyz/fr/explore/"></head>'
)
PAGE_DESCRIPTION_VIDE = (
    '<head><title>Explorer</title><meta name="description" content=""></head>'
)
PAGE_SANS_DESCRIPTION = "<head><title>Explorer</title></head>"


def test_la_description_est_extraite_de_la_page():
    module = _load()
    assert (
        module.extract_description(PAGE_AVEC_DESCRIPTION)
        == "Parcourez des milliers d'oeuvres."
    )


def test_une_description_vide_est_rendue_vide_et_non_absente():
    # C'est la panne exacte que ce controle existe pour attraper : la rendre
    # comme absente la confondrait avec une page sans balise du tout.
    module = _load()
    assert module.extract_description(PAGE_DESCRIPTION_VIDE) == ""


def test_une_page_sans_balise_description_rend_none():
    module = _load()
    assert module.extract_description(PAGE_SANS_DESCRIPTION) is None


# --- Un seul <title>, et le canonical annonce la bonne URL -----------------
#
# React 19 hisse ce qu'il rend sans effacer ce qu'il n'a pas produit : si le
# retrait du titre de la coquille regressait, la page porterait DEUX <title>
# et c'est le premier -- celui de la coquille, identique sur tout le site --
# qui compterait pour Google.


def test_une_page_saine_porte_un_seul_titre():
    module = _load()
    assert module.count_titles(PAGE_AVEC_DESCRIPTION) == 1


def test_deux_titres_sont_comptes_comme_deux():
    module = _load()
    doublon = "<head><title>Coquille</title><title>Page</title></head>"
    assert module.count_titles(doublon) == 2


def test_le_canonical_est_extrait():
    module = _load()
    assert (
        module.extract_canonical(PAGE_AVEC_DESCRIPTION)
        == "https://animetix.xyz/fr/explore/"
    )


def test_une_page_sans_canonical_rend_none():
    module = _load()
    assert module.extract_canonical(PAGE_SANS_DESCRIPTION) is None


# --- Deux verdicts, et un etat « en attente » ------------------------------
#
# Le script decide de deux choses sans rapport technique : si la
# re-verification AdSense peut etre demandee (chemin critique du 503), et si le
# referencement est en place. Une vignette de partage manquante ne doit pas
# retarder la premiere.
#
# Et la carte du monde ne PEUT PAS passer le jour du deploiement : le job qui
# la genere tourne a 5h. Un 202 ce jour-la est un etat attendu, pas une panne.


def test_un_controle_en_attente_n_est_pas_un_echec():
    # Sans ce niveau, le jour du deploiement se solde par un rouge permanent
    # et on prend l'habitude d'ignorer la sortie du script.
    module = _load()
    report = module.Report()
    report.section("SEO")
    report.pending("Carte du monde", "202 : job nocturne pas encore passe")
    assert report.failures == []
    assert report.pendings == ["Carte du monde"]


def test_les_echecs_sont_attribues_a_leur_section():
    module = _load()
    report = module.Report()
    report.section("AdSense")
    report.fail("ads.txt", "HTTP 404")
    report.section("SEO")
    report.fail("Image OG", "pointeur LFS")
    report.fail("Sitemap", "redirige")
    assert module.failures_by_section(report) == {
        "AdSense": ["ads.txt"],
        "SEO": ["Image OG", "Sitemap"],
    }


def test_un_succes_ne_compte_ni_comme_echec_ni_comme_attente():
    module = _load()
    report = module.Report()
    report.section("SEO")
    report.ok("Sitemap", "HTTP 200")
    assert report.failures == []
    assert report.pendings == []


# --- La carte du monde est-elle une VRAIE carte ? --------------------------
#
# Quatrieme panne du meme genre que les trois ci-dessus, et la plus trompeuse :
# elle rend 200 avec un corps valide ET un tableau non vide. Mesure en prod les
# 5 et 6 septembre 2026 : le graphe Neo4j n'etant pas peuple, Louvain rendait
# zero communaute chaque nuit et le repli d'exemple code en dur atteignait le
# cache servi. Le controle disait alors « 7 communautes en cache » -- le meme
# verdict que pour sept vraies. Il certifiait du faux.


def test_une_carte_reelle_n_est_pas_prise_pour_un_repli():
    module = _load()
    payload = [
        {"id": "community_0", "name": "Communaute Anime", "entities": ["Naruto"]},
    ]
    assert module.map_is_placeholder(payload) is False


def test_le_repli_d_exemple_est_reconnu_malgre_un_200_et_un_tableau_plein():
    module = _load()
    payload = [
        {
            "id": "community_dark_fantasy",
            "name": "Communaute Dark Fantasy & Seinen",
            "entities": ["Berserk"],
            "is_placeholder": True,
        },
    ]
    assert module.map_is_placeholder(payload) is True


def test_une_seule_communaute_d_exemple_suffit_a_disqualifier_la_carte():
    """`any`, pas `all` : une carte partiellement inventee n'est pas fiable."""
    module = _load()
    payload = [
        {"id": "a", "name": "Vraie", "entities": ["Naruto"]},
        {"id": "b", "name": "Exemple", "entities": ["Berserk"], "is_placeholder": True},
    ]
    assert module.map_is_placeholder(payload) is True


def test_le_controle_ne_certifie_PAS_une_carte_d_exemple():
    """Le coeur du sujet : quel que soit le niveau choisi, le verdict ne doit
    plus etre `ok`, sinon la sonde continue de certifier du contenu fabrique."""
    module = _load()
    report = module.Report()
    report.section("Test")
    payload = [{"id": "a", "name": "Exemple", "is_placeholder": True}]
    module._fetch = lambda url: (200, __import__("json").dumps(payload))

    module.check_world_map(report, "https://exemple.invalid")

    verdicts = [e for e in report.entries if "Carte du monde" in str(e)]
    assert verdicts, "le controle doit rendre un verdict"
    assert not any(
        "[OK]" in str(e) for e in verdicts
    ), "servir une carte d'exemple ne doit jamais se solder par un OK"


# --- Une carte reelle dont les resumes sont des messages d'erreur -----------
#
# Vu en prod le 2026-09-12, une heure apres le peuplement du graphe : 16 vraies
# communautes Louvain, aucune `is_placeholder`, et CHAQUE `summary` = « Echec
# critique : Tous les moteurs LLM ont echoue. Derniere erreur: GoogleGenAI ...
# API key not valid ... ». La sonde aurait dit [OK] 16 communautes : encore un
# controle qui compte sans lire.


def test_un_resume_qui_est_un_message_d_erreur_llm_est_reconnu():
    module = _load()
    payload = [
        {
            "id": "a",
            "name": "Action & Drama",
            "entities": ["Steins;Gate"],
            "summary": "Échec critique : Tous les moteurs LLM ont échoué. Dernière erreur: 400",
        },
        {
            "id": "b",
            "name": "Comedy",
            "entities": ["Gintama"],
            "summary": "Comedy regroupe 40 œuvres proches autour de : Comedy, Parody.",
        },
    ]
    assert module.map_summaries_are_failures(payload) == ["Action & Drama"]


def test_le_controle_ne_certifie_PAS_une_carte_aux_resumes_en_panne():
    module = _load()
    report = module.Report()
    report.section("Test")
    payload = [
        {
            "id": "a",
            "name": "Action & Drama",
            "entities": ["Steins;Gate"],
            "summary": "Échec critique : Tous les moteurs LLM ont échoué. Dernière erreur: 400",
        },
    ]
    module._fetch = lambda url: (200, __import__("json").dumps(payload))

    module.check_world_map(report, "https://exemple.invalid")

    # Les entrees sont des triplets (section, statut, label) : on lit le statut,
    # pas une chaine d'affichage -- `"[OK]" in str(triplet)` est toujours faux.
    statuts = [
        statut for _, statut, label in report.entries if label == "Carte du monde"
    ]
    assert statuts, "le controle doit rendre un verdict"
    assert (
        "ok" not in statuts
    ), "servir des messages d'erreur en guise de resumes ne doit jamais etre un OK"
    assert statuts == ["fail"], (
        "ce n'est pas un chantier long comme le graphe vide : c'est une panne "
        "visible par tout visiteur, elle doit rougir"
    )
