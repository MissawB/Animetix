"""Contrôle de remise en route de la prod après un rétablissement de facturation.

Contexte : le 2026-08-03 la facturation GCP a été coupée. Cloud Run a alors
renvoyé 503 sur *toutes* les requêtes et Cloud SQL est passé en SUSPENDED, alors
que `gcloud run services describe` continuait d'afficher `Ready: True` — d'où ce
script, qui vérifie l'état réellement observable depuis l'extérieur plutôt que
l'état déclaré par le plan de contrôle.

Il vérifie, dans l'ordre où les choses cassent :
  1. Cloud SQL n'est plus SUSPENDED  (sans base, tout le reste ment)
  2. les sauvegardes automatiques Cloud SQL sont activées
  3. les pages publiques répondent 200 (et pas le 503 « not available yet »)
  4. la page porte bien le snippet AdSense
  5. l'ID éditeur du snippet correspond à celui déclaré dans /ads.txt

Le point 5 est celui qui décide de la validation AdSense : un /ads.txt qui
répond 200 mais annonce un autre ID éditeur que le snippet de la page est
refusé, sans que rien ne le signale côté site.

Les messages affichés sont volontairement en ASCII : la console Windows
(cp1252) les mojibake sinon.

Usage :
    python scripts/verify/verify_prod_after_billing.py
    python scripts/verify/verify_prod_after_billing.py --base-url https://animetix.xyz

Code de sortie 0 si tout passe, 1 sinon.
"""

import argparse
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.request

DEFAULT_BASE_URL = "https://animetix.xyz"
PROJECT_ID = "animetix"
SQL_INSTANCE = "animetix-db"
TIMEOUT = 30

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


class Report:
    def __init__(self):
        self.failures = []

    def ok(self, label, detail):
        print(f"  [OK]  {label} : {detail}")

    def fail(self, label, detail):
        print(f"  [KO]  {label} : {detail}")
        self.failures.append(label)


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
        print("\n-- Infrastructure --")
        check_sql_not_suspended(report)
        check_sql_backups(report)

    print("\n-- Pages publiques --")
    check_page_up(report, "Accueil /fr/", f"{base_url}/fr/")
    check_page_up(report, "robots.txt", f"{base_url}/robots.txt", "User-agent")
    check_page_up(report, "sitemap.xml", f"{base_url}/sitemap.xml", "<urlset")

    print("\n-- AdSense --")
    check_adsense_consistency(report, base_url)

    print()
    if report.failures:
        print(
            f"ECHEC : {len(report.failures)} controle(s) en echec -> "
            f"{', '.join(report.failures)}"
        )
        print(
            "Ne pas demander la re-verification AdSense tant que tout n'est pas vert."
        )
        return 1
    print("OK : la prod est saine, la re-verification AdSense peut etre demandee.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
