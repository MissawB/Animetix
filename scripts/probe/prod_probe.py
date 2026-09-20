"""Sonde des labs contre la PROD (ou une révision candidate), avec un compte
Firebase de test — c'est ce qui a mesuré les 27 labs les 19 et 20/09/2026.

Réutilise la table PROBES, les fixtures et le verdict de `labs_e2e.py` ;
remplace l'utilisateur ORM par un jeton Firebase (signInWithPassword). Aucune
écriture en base autre que celles que le site fait lui-même. DÉBITE des Bx sur
le compte de test : lire le solde affiché.

    PROBE_ACCOUNT=/chemin/compte.json  python scripts/probe/prod_probe.py --stream soundscape
    PROBE_ACCOUNT=... PROBE_BASE=https://candidate---animetix-web-....run.app \\
        python scripts/probe/prod_probe.py --stream --group=C
    PROBE_ACCOUNT=... python scripts/probe/prod_probe.py --stream --extra debate simulator

`compte.json` = {"email": ..., "password": ...} — HORS du dépôt (scratchpad).
`--stream` : l'appel long en flux (`@long_call`, `Accept: text/event-stream`),
le chemin des pages ; sans lui, JSON sous 110 s comme la sonde locale.
`--extra` : ajoute les labs absents de la table locale (multiverse, archétypes,
carte, contrefactuel, débat). `--group=A|B|C` et des noms de labs filtrent.
`PROBE_REPORT=chemin.md` écrit le rapport de `labs_e2e.write_report`.
La clé Firebase web : `FIREBASE_WEB_API_KEY`, sinon `VITE_FIREBASE_API_KEY`
de `frontend/.env` (celle que le site embarque).
"""

from __future__ import annotations

import datetime
import io
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

import requests  # noqa: E402

from scripts.probe import labs_e2e as L  # noqa: E402

EXTRA = [
    # Les labs du hub absents de la table locale (CPU / texte / graphe).
    L.Probe(
        "multiverse", "A", "multiverse/catalog/", "GET", L._json(page_size=3), "results"
    ),
    L.Probe(
        "archetype", "A", "cognition/archetype-nexus/", "GET", L._json(), "archetypes"
    ),
    L.Probe("graph-map", "A", "graph/world-map/", "GET", L._json(), "0"),
    L.Probe(
        "simulator",
        "B",
        "cognition/counterfactual/",
        "POST",
        L._json(what_if="Et si Light Yagami n'avait jamais trouvé le Death Note ?"),
        "counterfactual_regret",
    ),
    L.Probe(
        "debate",
        "B",
        "cognition/debate-arena/",
        "POST",
        L._json(media_title="Death Note", topic="Light Yagami est-il un héros ?"),
        "judge_conclusion",
    ),
]


def firebase_web_key() -> str:
    key = os.environ.get("FIREBASE_WEB_API_KEY")
    if key:
        return key
    env = ROOT / "frontend" / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            if line.startswith("VITE_FIREBASE_API_KEY="):
                return line.split("=", 1)[1].strip().strip('"')
    raise SystemExit("FIREBASE_WEB_API_KEY absent (ni env, ni frontend/.env)")


def sign_in(account_path: str) -> str:
    acct = json.load(io.open(account_path, encoding="utf-8"))
    r = requests.post(
        "https://identitytoolkit.googleapis.com/v1/accounts:signInWithPassword"
        f"?key={firebase_web_key()}",
        headers={"Referer": "https://animetix.xyz/"},  # exigé par la clé
        json={
            "email": acct["email"],
            "password": acct["password"],
            "returnSecureToken": True,
        },
        timeout=60,
    )
    r.raise_for_status()
    return r.json()["idToken"]


def main(argv: list[str]) -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    base = os.environ.get("PROBE_BASE", "https://animetix.xyz").rstrip("/")
    only = [a for a in argv if not a.startswith("--")]
    groups = [g[len("--group=") :] for g in argv if g.startswith("--group=")]

    s = requests.Session()
    s.headers["Authorization"] = f"Bearer {sign_in(os.environ['PROBE_ACCOUNT'])}"
    if "--stream" in argv:
        s.headers["Accept"] = "text/event-stream, application/json;q=0.9"
        print("mode : flux SSE")
    L._vram_used_mb = lambda: None  # le GPU n'est pas ici

    t0 = time.perf_counter()
    me = s.get(f"{base}/api/v1/auth/me/", timeout=180)
    print(
        f"auth/me : HTTP {me.status_code} en {time.perf_counter() - t0:.1f}s, "
        f"solde {me.json().get('wallet_balance')}"
    )

    fixtures = L.ensure_fixtures(L.FIXTURES_DIR)
    table = L.PROBES + EXTRA if "--extra" in argv else L.PROBES
    probes = L.select_probes(table, groups=groups, only=only)
    print("lignes :", [p.lab for p in probes])
    results = L.run(base, s, probes, fixtures)
    out = os.environ.get("PROBE_REPORT")
    if out:
        L.write_report(
            results,
            {"base": base, "date": datetime.datetime.now().isoformat()},
            Path(out),
            gpu_budget=None,
        )
    print()
    print(f"{'lab':22} {'verdict':12} {'HTTP':>5} {'s':>7} {'dBx':>5}  détail")
    for x in results:
        print(
            f"{x.lab:22} {x.verdict:12} {str(x.status):>5} {x.latency_s:7.1f} "
            f"{str(x.bx_delta):>5}  {(x.detail or '')[:90]}"
        )
    print("solde final :", L._balance(base, s))


if __name__ == "__main__":
    main(sys.argv[1:])
