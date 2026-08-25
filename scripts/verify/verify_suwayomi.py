"""Vérifie que Suwayomi fonctionne réellement en production.

Ce n'est PAS un `/health`. Ce dépôt s'est fait piéger deux fois par une sonde
répondant « en ligne » pendant que le service était mort : un `/health` servi
par le service web ne dit rien de la VM, et un `/health` de Suwayomi ne dit rien
des sources. On parcourt donc la vraie chaîne, avec un verdict par étape.

Usage :
  python scripts/verify/verify_suwayomi.py                 # chaîne fonctionnelle
  python scripts/verify/verify_suwayomi.py --cold-start    # temps de réveil réel
  python scripts/verify/verify_suwayomi.py --sleep-check   # la VM se rendort-elle
  python scripts/verify/verify_suwayomi.py --status        # état courant, sans effet
"""

import argparse
import shutil
import subprocess
import sys
import time

import httpx

PROJECT = "animetix"
ZONE = "europe-west9-b"
INSTANCE = "animetix-suwayomi"
BASE_URL = "https://animetix.xyz"


def instance_status() -> str:
    # `shutil.which` : sous Windows le binaire est `gcloud.CMD`, et `subprocess`
    # sans shell ne le trouve pas seul. Même résolution que `deploy_suwayomi.py`.
    gcloud = shutil.which("gcloud") or "gcloud"
    result = subprocess.run(
        [
            gcloud,
            "compute",
            "instances",
            "describe",
            INSTANCE,
            f"--zone={ZONE}",
            f"--project={PROJECT}",
            "--format=value(status)",
        ],
        text=True,
        capture_output=True,
        check=True,
    )
    return result.stdout.strip()


class Report:
    """Un verdict par étape, et un code de sortie qui dit la vérité.

    Compter les échecs plutôt que s'arrêter au premier : savoir que la recherche
    passe mais que les pages non est une information, « ça a cassé » n'en est
    pas une.
    """

    def __init__(self):
        self.failures = 0

    def step(self, label, fn):
        try:
            value = fn()
            print(f"  ok        {label}")
            return value
        except Exception as exc:  # noqa: BLE001
            print(f"  ECHEC     {label} : {str(exc)[:160]}")
            self.failures += 1
            return None


def functional_chain(base_url: str, session: str | None) -> int:
    """Sources → recherche → fiche → chapitres → pages → une vraie image."""
    api = f"{base_url.rstrip('/')}/api/v1/explore/suwayomi"
    cookies = {"sessionid": session} if session else {}
    client = httpx.Client(timeout=180.0, cookies=cookies, follow_redirects=True)
    report = Report()

    def get_sources():
        response = client.get(f"{api}/sources/")
        response.raise_for_status()
        data = response.json()
        assert data, "aucune source"
        return data

    sources = report.step("sources", get_sources)
    if not sources:
        print("\nAucune source : la suite n'a pas de sens.")
        return 1

    # On vise une source MESURÉE utilisable en phase 0 plutôt que la première
    # venue : `Local source` est toujours vide, et l'utiliser ferait passer la
    # sonde pour cassée alors que tout va bien.
    usable = [s for s in sources if s["name"] == "Weeb Central"] or [
        s for s in sources if s["name"] != "Local source"
    ]
    source = usable[0]
    print(f"  (source d'essai : {source['name']} / {source['lang']})")

    def search():
        response = client.post(
            f"{api}/search/",
            json={"source_id": source["id"], "query": "", "page": 1},
        )
        response.raise_for_status()
        data = response.json()
        assert data.get("mangas"), "recherche vide"
        return data

    results = report.step(f"recherche sur {source['name']}", search)
    if not results:
        return 1
    manga_id = results["mangas"][0]["id"]

    report.step(
        "fiche",
        lambda: client.post(
            f"{api}/manga-details/", json={"suwayomi_manga_id": manga_id}
        ).raise_for_status(),
    )

    def chapters():
        response = client.post(
            f"{api}/manga-chapters/", json={"suwayomi_manga_id": manga_id}
        )
        response.raise_for_status()
        data = response.json()
        assert data, "aucun chapitre"
        return data

    chapter_list = report.step("chapitres", chapters)

    # L'image est l'étape qui compte : c'est la SEULE qui prouve que la chaîne
    # entière (source → Suwayomi → Caddy → Django → client) porte des octets.
    if chapter_list:

        def fetch_image():
            page_url = chapter_list[0].get("pageUrl") or chapter_list[0].get("url")
            assert page_url, "aucune URL de page dans le premier chapitre"
            response = client.get(
                f"{base_url.rstrip('/')}/api/v1/media/Manga/suwayomi-image/",
                params={"page_url": page_url},
            )
            response.raise_for_status()
            assert len(response.content) > 1000, "image suspecte (moins d'un kio)"
            cache = response.headers.get("Cache-Control", "")
            assert "max-age" in cache, f"pas de cache : {cache!r}"
            return len(response.content)

        report.step("image de page (octets + Cache-Control)", fetch_image)

    return 1 if report.failures else 0


def cold_start(base_url: str) -> int:
    """Mesure le démarrage à froid réel, machine éteinte au départ."""
    status = instance_status()
    if status != "TERMINATED":
        print(
            f"L'instance est {status} : éteins-la d'abord pour mesurer un vrai réveil."
        )
        return 1
    api = f"{base_url.rstrip('/')}/api/v1/explore/suwayomi/sources/"
    started = time.monotonic()
    with httpx.Client(timeout=60.0) as client:
        while time.monotonic() - started < 420:
            try:
                if client.get(api).status_code == 200:
                    print(f"démarrage à froid : {time.monotonic() - started:.0f} s")
                    return 0
            except httpx.HTTPError:
                pass
            time.sleep(5)
    print("pas de 200 en 7 minutes")
    return 1


def sleep_check(wait_minutes: int = 25) -> int:
    """La VM se rendort-elle vraiment ?

    C'est la SEULE preuve que le coût annoncé est le coût réel. Sans elle, une
    machine qui ne s'éteint jamais ne se manifeste que sur la facture — comme le
    job nocturne qui a brûlé quatre heures de GPU par nuit pendant des semaines.
    """
    print(f"attente de {wait_minutes} min sans trafic…")
    time.sleep(wait_minutes * 60)
    status = instance_status()
    print(f"statut : {status}")
    return 0 if status == "TERMINATED" else 1


def show_status(base_url: str) -> int:
    """État vu de la machine ET état annoncé par l'API, côte à côte.

    Les deux peuvent diverger, et c'est précisément ce qu'on veut voir : une VM
    RUNNING dont l'API dit `unreachable` est une panne de Suwayomi, pas de GCE.
    """
    print(f"instance GCE      : {instance_status()}")
    try:
        with httpx.Client(timeout=60.0) as client:
            response = client.get(
                f"{base_url.rstrip('/')}/api/v1/explore/suwayomi/status/"
            )
        print(f"API /status/      : {response.status_code} {response.text[:120]}")
    except httpx.HTTPError as exc:
        print(f"API /status/      : injoignable ({exc})")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default=BASE_URL)
    parser.add_argument(
        "--session", default=None, help="cookie sessionid d'un compte staff"
    )
    parser.add_argument("--cold-start", action="store_true")
    parser.add_argument("--sleep-check", action="store_true")
    parser.add_argument("--status", action="store_true")
    args = parser.parse_args()

    if args.status:
        return show_status(args.base_url)
    if args.cold_start:
        return cold_start(args.base_url)
    if args.sleep_check:
        return sleep_check()
    return functional_chain(args.base_url, args.session)


if __name__ == "__main__":
    sys.exit(main())
