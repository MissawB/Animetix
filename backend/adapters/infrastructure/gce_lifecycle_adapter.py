"""Pilotage de la VM Suwayomi via l'API Compute.

Utilise `google-api-python-client`, déjà présent dans `requirements-web.txt` :
aucune dépendance n'est ajoutée. L'API `discovery` rend des dictionnaires
bruts, ce qui rend le doublage trivial dans les tests.
"""

import datetime as dt
import logging
from typing import Any, Callable, Dict, Optional

from core.config import settings
from core.ports.compute_lifecycle_port import (
    ComputeLifecyclePort,
    WakeState,
    machine_state,
)

logger = logging.getLogger("animetix.suwayomi.lifecycle")


class GceLifecycleAdapter(ComputeLifecyclePort):
    def __init__(
        self,
        client: Any = None,
        now: Optional[Callable[[], dt.datetime]] = None,
    ) -> None:
        self._client = client
        self._now = now or (lambda: dt.datetime.now(dt.timezone.utc))

    def _service(self) -> Any:
        if self._client is None:
            from googleapiclient import discovery

            # `cache_discovery=False` : le cache sur disque de la découverte
            # écrit dans un répertoire qui n'existe pas sur Cloud Run et
            # produit un avertissement à chaque appel.
            self._client = discovery.build("compute", "v1", cache_discovery=False)
        return self._client

    def _target(self) -> Dict[str, str]:
        return {
            "project": settings.SUWAYOMI_GCE_PROJECT or "",
            "zone": settings.SUWAYOMI_GCE_ZONE or "",
            "instance": settings.SUWAYOMI_GCE_INSTANCE or "",
        }

    def _describe(self) -> Optional[Dict[str, Any]]:
        try:
            return self._service().instances().get(**self._target()).execute()
        except Exception as exc:
            # Droits manquants, instance supprimée, API en panne : aucun de ces
            # cas ne doit transformer un 503 explicite en 500.
            logger.warning("statut GCE illisible: %s", exc, exc_info=True)
            return None

    def peek(self) -> WakeState:
        instance = self._describe()
        if instance is None:
            return WakeState.UNREACHABLE
        return machine_state(instance.get("status") or "")

    def ensure_awake(self) -> WakeState:
        instance = self._describe()
        if instance is None:
            return WakeState.UNREACHABLE

        state = machine_state(instance.get("status") or "")
        if state is WakeState.ASLEEP:
            return WakeState.STARTING if self._start() else WakeState.UNREACHABLE
        if state is WakeState.STARTING:
            return WakeState.STARTING
        if state is WakeState.RUNNING:
            # La machine est debout mais Suwayomi ne répond pas : la JVM monte
            # encore, ou c'est une panne. La fenêtre de démarrage tranche.
            return (
                WakeState.STARTING
                if self._within_boot_grace(instance)
                else WakeState.UNREACHABLE
            )
        return WakeState.UNREACHABLE

    def _start(self) -> bool:
        try:
            self._service().instances().start(**self._target()).execute()
            return True
        except Exception as exc:
            # Course entre instances Cloud Run : un `start` concurrent échoue.
            # On répond quand même STARTING — si c'était en réalité un refus de
            # droits, le sondage suivant reverra TERMINATED, et le plafond de
            # reprises du front finira par afficher l'échec. Pas de verrou : un
            # verrou périmé bloquerait tous les réveils suivants.
            logger.warning("start GCE refusé: %s", exc, exc_info=True)
            return True

    def _within_boot_grace(self, instance: Dict[str, Any]) -> bool:
        raw = instance.get("lastStartTimestamp")
        if not raw:
            # Horodatage absent : on laisse sa chance au démarrage plutôt que
            # d'annoncer une panne sur une machine qui vient de se lever.
            return True
        try:
            started = dt.datetime.fromisoformat(raw)
        except ValueError:
            logger.warning("lastStartTimestamp illisible: %r", raw)
            return True
        age = (self._now() - started).total_seconds()
        return age < settings.SUWAYOMI_BOOT_GRACE_SECONDS
