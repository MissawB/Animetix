"""Contrôle de remise en route de la prod après un rétablissement de facturation.

Contexte : le 2026-08-03 la facturation GCP a été coupée. Cloud Run a alors
renvoyé 503 sur *toutes* les requêtes et Cloud SQL est passé en SUSPENDED, alors
que `gcloud run services describe` continuait d'afficher `Ready: True` — d'où ce
script, qui vérifie l'état réellement observable depuis l'extérieur plutôt que
l'état déclaré par le plan de contrôle.

Il rend **deux verdicts sans rapport technique**, et le message final dit lequel
bloque : le *verrou AdSense* (chemin critique du 503) et le *bilan SEO*. Une
vignette de partage manquante ne doit pas retarder la re-vérification AdSense.

Verrou AdSense, dans l'ordre où les choses cassent :
  1. Cloud SQL n'est plus SUSPENDED  (sans base, tout le reste ment)
  2. les sauvegardes automatiques Cloud SQL sont activées
  3. les pages publiques répondent 200 (et pas le 503 « not available yet »)
  4. la page porte bien le snippet AdSense
  5. l'ID éditeur du snippet correspond à celui déclaré dans /ads.txt

Le point 5 est celui qui décide de la validation AdSense : un /ads.txt qui
répond 200 mais annonce un autre ID éditeur que le snippet de la page est
refusé, sans que rien ne le signale côté site.

Bilan SEO — les cinq contrôles du jour du déploiement. Ils ont ceci en commun
que **chaque panne visée rend 200 OK avec un corps valide** : un contrôle
d'état HTTP ne suffit pas, il faut lire le contenu.
  6. /sitemap.xml répond 200 **sans redirection** (un 302 signifie que la route
     n'existe pas et que la requête retombe dans le catch-all i18n)
  7. les <loc> du sitemap sont sur le bon domaine — preuve observable que la
     migration 0063 est appliquée ; sinon Google rejette le fichier ENTIER
  8. l'image Open Graph est une vraie image et pas un pointeur Git LFS
  9. /fr/ et /en/ servent des descriptions **différentes et non vides** : la
     sonde la plus rentable, elle prouve d'un coup que la table de locales a
     été lue et que l'URL décide bien de la langue
 10. un seul <title> par page, et un canonical qui annonce l'URL demandée
 11. la Lore World Map est générée (202 = pas encore, voir ci-dessous)

Le contrôle 11 **ne peut pas passer le jour du déploiement** : le job qui
génère la carte tourne à 5h. Un 202 ce jour-là est un état attendu, pas une
panne — il est donc rapporté « en attente » (`[..]`) et ne compte pas comme un
échec. Sans ce niveau, le jour J se solderait par un rouge permanent et on
prendrait l'habitude d'ignorer la sortie.

Les messages affichés sont volontairement en ASCII : la console Windows
(cp1252) les mojibake sinon.

Usage :
    python scripts/verify/verify_prod_after_billing.py
    python scripts/verify/verify_prod_after_billing.py --base-url https://animetix.xyz

Code de sortie 0 si tout passe, 1 sinon.
"""

import argparse
import json
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request

DEFAULT_BASE_URL = "https://animetix.xyz"
PROJECT_ID = "animetix"
SQL_INSTANCE = "animetix-db"
TIMEOUT = 30
OG_IMAGE_PATH = "/static/img/og-default.png"
WORLD_MAP_PATH = "/api/v1/graph/world-map/"

# Cloud Run ne renvoie pas ce texte via une page d'erreur applicative : il vient
# du frontend Google quand le service est injoignable (facturation coupée).
# Le Worker Cloudflare relaie ce 503 tel quel, sauf quand son propre fetch()
# échoue — il renvoie alors un 500 sans le marqueur. On traite donc tout 5xx
# comme le même symptôme, le marqueur ne servant qu'à confirmer.
BILLING_503_MARKER = "The service you requested is not available yet"


def _gcloud():
    """Résout l'exécutable gcloud (gcloud.cmd sous Windows, gcloud sinon)."""
    for candidate in ("gcloud.cmd", "gcloud"):
        resolved = shutil.which(candidate)
        if resolved:
            return resolved
    return None


def _run_gcloud(args):
    """Exécute gcloud et renvoie (ok, sortie). Ne lève jamais."""
    executable = _gcloud()
    if executable is None:
        return False, "gcloud introuvable dans le PATH"
    try:
        result = subprocess.run(
            [executable] + args,
            text=True,
            capture_output=True,
            timeout=180,
        )
    except subprocess.TimeoutExpired:
        return False, "gcloud n'a pas repondu en 180s"
    if result.returncode != 0:
        message = (result.stderr or result.stdout).strip().splitlines()
        return False, message[0] if message else "echec sans message"
    return True, result.stdout.strip()


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Ne suit aucune redirection : c'est le 302 lui-meme qu'on veut voir."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_NO_REDIRECT_OPENER = urllib.request.build_opener(_NoRedirectHandler)


def _fetch_no_redirect(url):
    """Comme _fetch, mais rend le 3xx au lieu de le suivre."""
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "animetix-prod-verify/1.0"},
    )
    try:
        with _NO_REDIRECT_OPENER.open(request, timeout=TIMEOUT) as response:
            return response.status, response.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as http_error:
        body = http_error.read().decode("utf-8", errors="replace")
        return http_error.code, body
    except Exception as network_error:
        return None, str(network_error)


def _fetch_bytes(url, max_bytes=64):
    """Premiers octets d'une URL, sans decodage. status None si injoignable."""
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "animetix-prod-verify/1.0"},
    )
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            return response.status, response.read(max_bytes)
    except urllib.error.HTTPError as http_error:
        return http_error.code, http_error.read(max_bytes)
    except Exception:
        return None, b""


def _fetch(url):
    """Récupère une URL. Renvoie (status, corps). status None si injoignable."""
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "animetix-prod-verify/1.0"},
    )
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            return response.status, response.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as http_error:
        body = http_error.read().decode("utf-8", errors="replace")
        return http_error.code, body
    except Exception as network_error:  # DNS, TLS, timeout...
        return None, str(network_error)


# --- Lecture des reponses -------------------------------------------------
#
# Les trois pannes que ces predicats attrapent rendent toutes 200 OK avec un
# corps valide : un controle d'etat HTTP ne suffit pas, il faut lire.

LOC_RE = re.compile(r"<loc>\s*([^<\s]+)\s*</loc>")
META_DESCRIPTION_RE = re.compile(r'<meta[^>]*name="description"[^>]*>', re.IGNORECASE)
CANONICAL_LINK_RE = re.compile(r'<link[^>]*rel="canonical"[^>]*>', re.IGNORECASE)
CONTENT_ATTR_RE = re.compile(r'content="([^"]*)"', re.IGNORECASE)
HREF_ATTR_RE = re.compile(r'href="([^"]*)"', re.IGNORECASE)

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
LFS_POINTER_PREFIX = b"version https://git-lfs"


def foreign_sitemap_hosts(body, expected_host):
    """Hotes des <loc> qui ne sont pas `expected_host`. None si aucun <loc>.

    C'est la preuve observable que la migration ``0063`` est appliquee : sans
    elle, ``django_site`` porte encore ``example.com``, ``get_current_site()``
    le rend, et chaque URL du fichier sort sur ce domaine. Google rejette alors
    le sitemap **entier** en silence.

    Un ``<urlset>`` vide rend None plutot qu'une liste vide : sans ca,
    « aucun hote etranger » serait vrai par vacuite.
    """
    locations = LOC_RE.findall(body)
    if not locations:
        return None
    hosts = {urllib.parse.urlsplit(loc).netloc for loc in locations}
    return sorted(host for host in hosts if host and host != expected_host)


def image_verdict(head):
    """'png', 'lfs-pointer' ou 'unknown' pour les premiers octets d'un fichier.

    Nommer le pointeur plutot que de le refuser en bloc oriente le diagnostic
    vers ``.gitattributes`` et l'etape d'hydratation, pas vers le build.
    """
    if head.startswith(PNG_SIGNATURE):
        return "png"
    if head.startswith(LFS_POINTER_PREFIX):
        return "lfs-pointer"
    return "unknown"


def extract_description(html):
    """Contenu de <meta name="description">, '' si vide, None si absente.

    La distinction compte : une description **vide** est la signature d'une
    table de locales illisible (chaque page sert alors content=""), une
    description **absente** est une page qui n'a pas de metadonnees du tout.
    """
    tag = META_DESCRIPTION_RE.search(html)
    if tag is None:
        return None
    content = CONTENT_ATTR_RE.search(tag.group(0))
    return content.group(1) if content else None


def count_titles(html):
    """Nombre de balises <title> ouvrantes.

    React 19 hisse ce qu'il rend sans effacer ce qu'il n'a pas produit : si le
    retrait du titre de la coquille regressait, la page en porterait deux et
    c'est le premier -- celui de la coquille, identique sur tout le site -- qui
    compterait pour Google.
    """
    return len(re.findall(r"<title[\s>]", html, re.IGNORECASE))


def extract_canonical(html):
    """href du <link rel="canonical">, ou None."""
    tag = CANONICAL_LINK_RE.search(html)
    if tag is None:
        return None
    href = HREF_ATTR_RE.search(tag.group(0))
    return href.group(1) if href else None


def check_sql_not_suspended(report):
    ok, output = _run_gcloud(
        [
            "sql",
            "instances",
            "describe",
            SQL_INSTANCE,
            f"--project={PROJECT_ID}",
            "--format=value(state)",
        ]
    )
    if not ok:
        report.fail("Cloud SQL", f"etat illisible : {output}")
        return
    state = output.strip()
    if state == "RUNNABLE":
        report.ok("Cloud SQL", f"{SQL_INSTANCE} est {state}")
    else:
        report.fail(
            "Cloud SQL",
            f"{SQL_INSTANCE} est {state} (attendu RUNNABLE) : facturation non "
            "retablie, ou instance non redemarree",
        )


def check_sql_backups(report):
    ok, output = _run_gcloud(
        [
            "sql",
            "instances",
            "describe",
            SQL_INSTANCE,
            f"--project={PROJECT_ID}",
            "--format=value(settings.backupConfiguration.enabled)",
        ]
    )
    if not ok:
        report.fail("Sauvegardes SQL", f"configuration illisible : {output}")
        return
    if output.strip().lower() == "true":
        report.ok("Sauvegardes SQL", "sauvegardes automatiques activees")
    else:
        report.fail(
            "Sauvegardes SQL",
            "sauvegardes automatiques DESACTIVEES : la prod tourne sans filet "
            "(voir docs/RUNBOOK_BILLING_RESTORE.md)",
        )


def check_page_up(report, label, url, expect_marker=None):
    """Vérifie qu'une URL répond 200 et, si demandé, contient un marqueur."""
    status, body = _fetch(url)
    if status is None:
        report.fail(label, f"injoignable : {body}")
        return None
    if status != 200:
        detail = f"HTTP {status}"
        if BILLING_503_MARKER in body:
            detail += " (facturation GCP coupee : marqueur Cloud Run present)"
        elif 500 <= status < 600:
            detail += " (5xx : facturation GCP coupee ou origine HS)"
        report.fail(label, detail)
        return None
    if expect_marker and expect_marker not in body:
        report.fail(label, f"HTTP 200 mais '{expect_marker}' absent du corps")
        return body
    report.ok(label, "HTTP 200")
    return body


def check_adsense_consistency(report, base_url):
    """L'ID éditeur du snippet de la page doit être celui déclaré dans ads.txt."""
    ads_status, ads_body = _fetch(f"{base_url}/ads.txt")
    if ads_status != 200:
        report.fail("ads.txt", f"HTTP {ads_status}")
        return
    ads_ids = set(re.findall(r"pub-\d{16}", ads_body))
    if not ads_ids:
        report.fail("ads.txt", "aucun ID editeur 'pub-...' dans le fichier")
        return
    report.ok("ads.txt", f"HTTP 200, ID(s) declare(s) : {', '.join(sorted(ads_ids))}")

    page_status, page_body = _fetch(f"{base_url}/fr/")
    if page_status != 200:
        report.fail(
            "Snippet AdSense",
            "page inaccessible : coherence de l'ID non verifiable",
        )
        return
    if "adsbygoogle" not in page_body:
        report.fail(
            "Snippet AdSense",
            "aucun 'adsbygoogle' dans la page : AdSense ne peut pas valider le "
            "site (verifier VITE_ADSENSE_CLIENT au build)",
        )
        return
    page_ids = set(re.findall(r"pub-\d{16}", page_body))
    if not page_ids:
        report.fail(
            "Snippet AdSense",
            "snippet present mais sans ID editeur (VITE_ADSENSE_CLIENT vide au build ?)",
        )
        return
    if page_ids & ads_ids:
        report.ok(
            "Coherence AdSense",
            f"l'ID de la page ({', '.join(sorted(page_ids))}) est declare dans ads.txt",
        )
    else:
        report.fail(
            "Coherence AdSense",
            f"la page annonce {', '.join(sorted(page_ids))} mais ads.txt declare "
            f"{', '.join(sorted(ads_ids))} : AdSense refusera",
        )


def check_sitemap(report, base_url):
    """200 **direct** (pas 302) et des <loc> sur le bon domaine.

    Le controle historique passait par ``_fetch``, qui suit les redirections en
    silence : un 302 vers le catch-all i18n rendait ``status == 200`` sur la
    page finale, et seul le marqueur ``<urlset`` rattrapait le coup.
    """
    status, body = _fetch_no_redirect(f"{base_url}/sitemap.xml")
    if status is None:
        report.fail("sitemap.xml", f"injoignable : {body}")
        return
    if 300 <= status < 400:
        report.fail(
            "sitemap.xml",
            f"HTTP {status} : la route n'existe pas en prod, la requete retombe "
            "dans le catch-all i18n (web pas deploye)",
        )
        return
    if status != 200:
        report.fail("sitemap.xml", f"HTTP {status}")
        return
    report.ok("sitemap.xml", "HTTP 200, sans redirection")

    expected_host = urllib.parse.urlsplit(base_url).netloc
    foreign = foreign_sitemap_hosts(body, expected_host)
    if foreign is None:
        report.fail("Domaine du sitemap", "aucun <loc> dans le fichier")
    elif foreign:
        report.fail(
            "Domaine du sitemap",
            f"URLs sur {', '.join(foreign)} au lieu de {expected_host} : "
            "migration 0063 non appliquee, Google rejette le fichier ENTIER",
        )
    else:
        report.ok(
            "Domaine du sitemap",
            f"toutes les URLs sur {expected_host} (migration 0063 appliquee)",
        )


def check_og_image(report, base_url):
    url = f"{base_url}{OG_IMAGE_PATH}"
    status, head = _fetch_bytes(url)
    if status != 200:
        report.fail("Image OG", f"HTTP {status} sur {url}")
        return
    verdict = image_verdict(head)
    if verdict == "png":
        report.ok("Image OG", "vraie image PNG")
    elif verdict == "lfs-pointer":
        report.fail(
            "Image OG",
            "pointeur Git LFS servi en image/png : les cartes de partage n'ont "
            "pas de vignette (verifier .gitattributes et l'hydratation du deploiement)",
        )
    else:
        report.fail("Image OG", "ni PNG ni pointeur LFS : contenu inattendu")


def check_locale_table_loaded(report, base_url):
    """Deux langues, deux descriptions non vides et differentes.

    La sonde la plus rentable du lot : si la table de locales est illisible,
    ``_compose_description`` rend '' et chaque page sert ``content=""`` en
    200 OK avec du HTML valide. Deux descriptions distinctes prouvent d'un coup
    que la table a ete lue **et** que la resolution de langue fonctionne.
    """
    fr_status, fr_body = _fetch(f"{base_url}/fr/explore/")
    en_status, en_body = _fetch(f"{base_url}/en/explore/")
    if fr_status != 200 or en_status != 200:
        report.fail(
            "Table de locales",
            f"pages inaccessibles (fr {fr_status}, en {en_status})",
        )
        return
    fr_description = extract_description(fr_body)
    en_description = extract_description(en_body)
    if fr_description is None or en_description is None:
        report.fail("Table de locales", "aucune balise description servie")
        return
    if not fr_description or not en_description:
        report.fail(
            "Table de locales",
            "description VIDE : la table de locales n'a pas ete lue "
            "(verifier SEO_LOCALES_DIR dans la revision Cloud Run)",
        )
        return
    if fr_description == en_description:
        report.fail(
            "Table de locales",
            "les deux langues servent la meme description : l'URL ne decide pas "
            "de la langue, les hreflang annoncent deux versions inexistantes",
        )
        return
    report.ok("Table de locales", "deux descriptions distinctes et non vides")


def check_head_shape(report, base_url):
    """Un seul <title>, et un canonical qui annonce l'URL demandee."""
    url = f"{base_url}/fr/explore/"
    status, body = _fetch(url)
    if status != 200:
        report.fail("Forme du <head>", f"HTTP {status} sur {url}")
        return

    titles = count_titles(body)
    if titles == 1:
        report.ok("Titre unique", "un seul <title>")
    elif titles == 0:
        report.fail("Titre unique", "aucun <title> dans la page")
    else:
        report.fail(
            "Titre unique",
            f"{titles} <title> : le retrait du titre de coquille a regresse, et "
            "c'est le PREMIER qui compte pour Google",
        )

    canonical = extract_canonical(body)
    if canonical == url:
        report.ok("Canonical", canonical)
    elif canonical is None:
        report.fail("Canonical", "absent de la page")
    else:
        report.fail("Canonical", f"{canonical} au lieu de {url}")


def map_is_placeholder(payload):
    """La carte servie vient-elle du repli d'exemple code en dur ?

    Panne la plus trompeuse de ce script : elle rend 200, un corps valide ET un
    tableau non vide. Mesure en prod les 5 et 6 septembre 2026 -- le graphe
    Neo4j n'etant pas peuple, Louvain rendait zero communaute chaque nuit et
    `_generate_mock_communities()` atteignait le cache servi. Le controle
    annoncait « 7 communautes en cache », le meme verdict que pour sept vraies.

    `any` et non `all` : une carte partiellement inventee n'est pas fiable.
    """
    return any(
        isinstance(community, dict) and community.get("is_placeholder")
        for community in payload
    )


# Prefixe des echecs doux de la chaine d'inference (`InferenceResponse.failure`).
# Tant que `LLMService.generate` rendait ce texte comme une generation, il
# finissait dans le cache servi.
LLM_FAILURE_PREFIXES = ("Échec critique", "Echec critique")


def map_summaries_are_failures(payload):
    """Noms des communautes dont le resume est un message d'erreur LLM.

    Vu en prod le 2026-09-12, une heure apres le peuplement du graphe : 16
    vraies communautes Louvain, aucune `is_placeholder`, et CHAQUE resume =
    « Echec critique : Tous les moteurs LLM ont echoue. Derniere erreur:
    GoogleGenAI ... API key not valid ... », detail de l'API compris, servi a
    tout visiteur. Sans ce predicat, le controle aurait dit [OK] 16
    communautes -- il comptait sans lire.
    """
    return [
        str(community.get("name") or community.get("id") or "?")
        for community in payload
        if isinstance(community, dict)
        and str(community.get("summary") or "")
        .lstrip()
        .startswith(LLM_FAILURE_PREFIXES)
    ]


def check_world_map(report, base_url):
    """202 = jamais generee (attendu le jour J), 200 + tableau = job passe."""
    status, body = _fetch(f"{base_url}{WORLD_MAP_PATH}")
    if status == 202:
        report.pending(
            "Carte du monde",
            "202 : jamais generee, le job nocturne de 5h n'est pas encore passe",
        )
        return
    if status != 200:
        report.fail("Carte du monde", f"HTTP {status}")
        return
    try:
        payload = json.loads(body)
    except ValueError:
        report.fail("Carte du monde", "200 mais reponse illisible")
        return
    if not (isinstance(payload, list) and payload):
        report.fail("Carte du monde", "200 mais charge utile vide")
        return
    if map_is_placeholder(payload):
        # `pending` et non `fail`, deliberement : le graphe a peupler est un
        # chantier long, et le Report documente lui-meme qu'un rouge permanent
        # finit par etre ignore. Ce qui comptait est qu'il ne dise plus `ok` --
        # il certifiait du contenu fabrique.
        report.pending(
            "Carte du monde",
            f"{len(payload)} communautes en cache, mais ce sont les communautes "
            "D'EXEMPLE codees en dur : le graphe Neo4j n'est pas peuple, donc "
            "Louvain rend zero communaute et le repli prend le relais",
        )
        return
    en_panne = map_summaries_are_failures(payload)
    if en_panne:
        # `fail`, pas `pending` : ce n'est pas le chantier long du graphe
        # vide, c'est une panne lisible par tout visiteur, et elle fuit le
        # detail d'une erreur d'API.
        report.fail(
            "Carte du monde",
            f"{len(en_panne)}/{len(payload)} communautes ont pour resume un "
            f"message d'erreur LLM (« Echec critique ... ») : {', '.join(en_panne[:3])}",
        )
        return
    report.ok("Carte du monde", f"{len(payload)} communautes en cache")


class Report:
    """Journal des controles, groupe par section.

    Trois niveaux, pas deux. Un controle « en attente » n'est pas un echec :
    la carte du monde ne peut pas etre generee le jour du deploiement, son job
    tournant a 5h. Sans ce niveau, le jour J se solderait par un rouge
    permanent et on prendrait l'habitude d'ignorer la sortie.
    """

    def __init__(self):
        self.failures = []
        self.pendings = []
        self.entries = []
        self.current_section = None

    def section(self, name):
        self.current_section = name
        print(f"\n-- {name} --")

    def ok(self, label, detail):
        print(f"  [OK]  {label} : {detail}")
        self.entries.append((self.current_section, "ok", label))

    def fail(self, label, detail):
        print(f"  [KO]  {label} : {detail}")
        self.failures.append(label)
        self.entries.append((self.current_section, "fail", label))

    def pending(self, label, detail):
        print(f"  [..]  {label} : {detail}")
        self.pendings.append(label)
        self.entries.append((self.current_section, "pending", label))


def failures_by_section(report):
    """{section: [labels en echec]} — decide quel verdict bloque."""
    grouped = {}
    for section, level, label in report.entries:
        if level == "fail":
            grouped.setdefault(section, []).append(label)
    return grouped


def main():
    parser = argparse.ArgumentParser(
        description="Controle la remise en route de la prod apres retablissement "
        "de la facturation GCP, avant toute re-verification AdSense."
    )
    parser.add_argument(
        "--base-url",
        default=DEFAULT_BASE_URL,
        help=f"racine du site a controler (defaut : {DEFAULT_BASE_URL})",
    )
    parser.add_argument(
        "--skip-gcloud",
        action="store_true",
        help="ne controler que le HTTP (utile sans gcloud authentifie)",
    )
    args = parser.parse_args()
    base_url = args.base_url.rstrip("/")

    report = Report()

    if not args.skip_gcloud:
        report.section("Infrastructure")
        check_sql_not_suspended(report)
        check_sql_backups(report)

    report.section("Pages publiques")
    check_page_up(report, "Accueil /fr/", f"{base_url}/fr/")
    check_page_up(report, "robots.txt", f"{base_url}/robots.txt", "User-agent")

    report.section("AdSense")
    check_adsense_consistency(report, base_url)

    report.section("SEO")
    check_sitemap(report, base_url)
    check_og_image(report, base_url)
    check_locale_table_loaded(report, base_url)
    check_head_shape(report, base_url)
    check_world_map(report, base_url)

    grouped = failures_by_section(report)
    adsense_blockers = [
        section
        for section in ("Infrastructure", "Pages publiques", "AdSense")
        if section in grouped
    ]

    print("\n-- Verdicts --")
    if adsense_blockers:
        print(
            f"  VERROU AdSense : BLOQUE par {', '.join(adsense_blockers)}. "
            "Ne pas demander la re-verification."
        )
    else:
        print("  VERROU AdSense : leve, la re-verification peut etre demandee.")

    if "SEO" in grouped:
        print(f"  SEO : en echec -> {', '.join(grouped['SEO'])}")
    elif report.pendings:
        print(
            f"  SEO : en place, {len(report.pendings)} controle(s) en attente "
            f"({', '.join(report.pendings)}) — relancer apres le prochain job nocturne."
        )
    else:
        print("  SEO : en place.")

    print()
    if report.failures:
        print(f"ECHEC : {len(report.failures)} controle(s) en echec.")
        return 1
    if report.pendings:
        print("OK : rien en echec. Des controles restent en attente (voir ci-dessus).")
        return 0
    print("OK : la prod est saine et le referencement est en place.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
