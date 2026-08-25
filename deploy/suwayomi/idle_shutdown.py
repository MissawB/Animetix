#!/usr/bin/env python3
"""Éteint la VM Suwayomi quand plus personne ne s'en sert.

Exécuté par `suwayomi-idle.timer` toutes les deux minutes. La décision est
isolée dans `should_shutdown`, une fonction pure testée dans le dépôt
(`tests/deploy/test_idle_shutdown.py`) : c'est la seule partie qui peut se
tromper de façon coûteuse, et du bash sur une VM est du code que personne ne
relit et que rien ne vérifie.
"""

import json
import os
import subprocess
import sys
import time
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Tuple

ACCESS_LOG = Path(os.environ.get("SUWAYOMI_ACCESS_LOG", "/var/log/caddy/access.log"))
SUWAYOMI_URL = os.environ.get("SUWAYOMI_LOCAL_URL", "http://127.0.0.1:4568")


@dataclass(frozen=True)
class ShutdownInputs:
    idle_seconds: float
    queue_length: int
    uptime_seconds: float
    awake_seconds: float


@dataclass(frozen=True)
class ShutdownPolicy:
    idle_timeout_s: float
    min_uptime_s: float
    max_awake_s: float


def should_shutdown(inputs: ShutdownInputs, policy: ShutdownPolicy) -> Tuple[bool, str]:
    """Décide de l'extinction, et dit pourquoi.

    L'ordre des règles est significatif : l'uptime minimal passe AVANT le
    plafond dur, sinon un plafond mal configuré éteindrait la machine dès
    l'allumage et elle oscillerait sans jamais servir.
    """
    if inputs.uptime_seconds < policy.min_uptime_s:
        return False, "démarrage récent, on laisse arriver la première requête"

    if inputs.awake_seconds >= policy.max_awake_s:
        # Garde-fou budgétaire : il l'emporte même sur une file non vide.
        return True, "plafond d'éveil atteint"

    if inputs.queue_length > 0:
        return False, f"téléchargement en cours ({inputs.queue_length} en file)"

    if inputs.idle_seconds < policy.idle_timeout_s:
        return False, f"requête il y a {int(inputs.idle_seconds)} s"

    return True, f"inactif depuis {inputs.idle_seconds:.0f} s"


def _idle_seconds() -> float:
    """Âge de la dernière requête relayée par Caddy.

    Journal absent = aucune requête depuis le démarrage : on rend un âge infini
    plutôt que zéro, sinon une VM réveillée par erreur et jamais sollicitée
    resterait allumée pour toujours.
    """
    try:
        return time.time() - ACCESS_LOG.stat().st_mtime
    except FileNotFoundError:
        return float("inf")


def _queue_length() -> int:
    """Taille de la file de téléchargement.

    En cas d'échec, rend 1 (« occupé ») et non 0 : ne pas savoir ne doit jamais
    autoriser à tuer un téléchargement en cours.
    """
    payload = json.dumps({"query": "{downloadStatus{queue{position}}}"}).encode()
    request = urllib.request.Request(
        f"{SUWAYOMI_URL}/api/graphql",
        data=payload,
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            body = json.load(response)
        return len(body["data"]["downloadStatus"]["queue"])
    except Exception as exc:  # noqa: BLE001
        print(f"file illisible ({exc}) — on suppose occupé", file=sys.stderr)
        return 1


def _uptime_seconds() -> float:
    return float(Path("/proc/uptime").read_text().split()[0])


def main() -> int:
    policy = ShutdownPolicy(
        idle_timeout_s=float(os.environ.get("IDLE_TIMEOUT_MINUTES", "20")) * 60,
        min_uptime_s=float(os.environ.get("MIN_UPTIME_MINUTES", "5")) * 60,
        max_awake_s=float(os.environ.get("MAX_AWAKE_HOURS", "6")) * 3600,
    )
    uptime = _uptime_seconds()
    inputs = ShutdownInputs(
        idle_seconds=_idle_seconds(),
        queue_length=_queue_length(),
        uptime_seconds=uptime,
        # La machine est éteinte entre deux usages : son uptime EST sa durée
        # d'éveil courante.
        awake_seconds=uptime,
    )
    decision, reason = should_shutdown(inputs, policy)
    print(f"{'extinction' if decision else 'maintien'} : {reason}")
    if decision:
        subprocess.run(["/sbin/shutdown", "-h", "now"], check=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
