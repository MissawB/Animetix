#!/usr/bin/env python3
"""Rejoue le dépôt d'extensions et les installations, de façon idempotente.

Remplace la séquence faite à la main en local : ajouter le dépôt Keiyoushi,
rafraîchir la liste, installer les paquets déclarés. Versionner cette liste est
ce qui rend la VM reconstructible — l'état opaque d'un disque copié ne l'est
pas.

Noms GraphQL vérifiés par introspection sur Suwayomi v2.3.2243 le 2026-08-25 :
c'est `addExtensionStore(input:{indexUrl})` et la requête `extensionStores`.
`createExtensionRepo` / `extensionRepos` n'existent PAS sur cette version — ils
rendent un `FieldUndefined`, pas un échec réseau.
"""

import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict, Optional

HERE = Path(__file__).resolve().parent
CONFIG = json.loads((HERE / "extensions.json").read_text(encoding="utf-8"))
URL = "http://127.0.0.1:4568/api/graphql"


def query(
    document: str, variables: Optional[Dict[str, Any]] = None, timeout: int = 600
) -> Dict[str, Any]:
    payload = json.dumps({"query": document, "variables": variables or {}}).encode()
    request = urllib.request.Request(
        URL, data=payload, headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        body = json.load(response)
    if body.get("errors"):
        raise RuntimeError(json.dumps(body["errors"])[:400])
    return body["data"]


def wait_for_suwayomi(timeout_s: int = 900) -> None:
    """Attend que la JVM réponde.

    Sans cette attente, le provisionnement échouerait au premier démarrage et la
    VM repartirait vide — avec un fichier témoin posé, donc sans nouvelle
    tentative.

    900 s et non 300 : le PREMIER démarrage initialise la base H2 sur un
    e2-small, et 300 s n'ont pas suffi lors du déploiement réel du 2026-08-25.
    Les réveils suivants sont bien plus rapides, mais c'est le premier qui
    décide si la VM se provisionne ou repart vide.
    """
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        try:
            query("{aboutServer{version}}", timeout=15)
            return
        except (urllib.error.URLError, OSError, RuntimeError):
            time.sleep(5)
    raise SystemExit("Suwayomi n'a pas répondu dans le délai imparti")


def ensure_repo() -> None:
    # Suwayomi NORMALISE l'URL fournie : on lui passe `.../repo/index.min.json`
    # et il enregistre `https://github.com/keiyoushi/extensions/raw/repo/index.pb`
    # (constaté le 2026-08-25). Comparer la valeur de configuration à ce qui est
    # stocké ne correspondrait JAMAIS, et le dépôt serait ré-ajouté à chaque
    # démarrage. On compare donc sur une empreinte stable de l'URL.
    stem = CONFIG["repo"].split("://", 1)[-1].split("/")[1]  # ex. "keiyoushi"
    existing = [
        node["indexUrl"]
        for node in query("{extensionStores{nodes{indexUrl name}}}")["extensionStores"][
            "nodes"
        ]
    ]
    if any(stem in url for url in existing):
        print(f"dépôt déjà présent : {existing}")
        return
    result = query(
        "mutation($u:String!){addExtensionStore(input:{indexUrl:$u})"
        "{extensionStore{name indexUrl}}}",
        {"u": CONFIG["repo"]},
    )
    print("dépôt ajouté :", result["addExtensionStore"]["extensionStore"])


def install_packages() -> None:
    # `fetchExtensions` télécharge l'index complet : plusieurs minutes au
    # premier appel, d'où le timeout généreux par défaut de `query`.
    print("fetchExtensions…", flush=True)
    query("mutation{fetchExtensions(input:{}){extensions{pkgName}}}")

    installed = {
        node["pkgName"]
        for node in query("{extensions{nodes{pkgName isInstalled}}}")["extensions"][
            "nodes"
        ]
        if node["isInstalled"]
    }
    for package in CONFIG["packages"]:
        if package in installed:
            print(f"{package} : déjà installé")
            continue
        query(
            "mutation($p:String!){updateExtension(input:{id:$p,patch:{install:true}})"
            "{extension{pkgName}}}",
            {"p": package},
        )
        print(f"{package} : installé", flush=True)


def enable_cloudflare_bypass() -> None:
    """Branche Suwayomi sur le conteneur FlareSolverr.

    Sans ce reglage, Suwayomi refuse TOUT site protege par Cloudflare avec
    « Cloudflare bypass currently disabled » — un message qui ressemble a un
    blocage cote source alors que c'est un service simplement non branche.
    C'est ce qui a fait classer Mangakawaii comme « bloquee depuis GCP » a tort
    le 2026-08-26.

    `172.17.0.1` est la passerelle du reseau bridge Docker : Suwayomi tourne
    dans son propre reseau et n'atteindrait pas `localhost:8191`.
    """
    result = query(
        "mutation{setSettings(input:{settings:{flareSolverrEnabled:true,"
        'flareSolverrUrl:"http://172.17.0.1:8191",flareSolverrTimeout:120}})'
        "{settings{flareSolverrEnabled flareSolverrUrl}}}"
    )
    print("contournement Cloudflare :", result["setSettings"]["settings"])


def main() -> int:
    wait_for_suwayomi()
    enable_cloudflare_bypass()
    ensure_repo()
    install_packages()
    sources = query("{sources{nodes{id name lang}}}")["sources"]["nodes"]
    print(f"{len(sources)} sources actives")
    return 0


if __name__ == "__main__":
    sys.exit(main())
