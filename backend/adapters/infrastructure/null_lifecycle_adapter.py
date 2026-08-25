"""Défaut : il n'y a aucune machine à piloter (développement local, CI).

Rend `UNREACHABLE` dans les deux cas, jamais `ASLEEP` ni `STARTING`. En local,
un Suwayomi muet est un Suwayomi qu'il faut lancer à la main : annoncer une
machine « en veille » ou « en démarrage » ferait tourner la reprise du front
sur un serveur que personne ne va allumer.
"""

from core.ports.compute_lifecycle_port import ComputeLifecyclePort, WakeState


class NullLifecycleAdapter(ComputeLifecyclePort):
    def peek(self) -> WakeState:
        return WakeState.UNREACHABLE

    def ensure_awake(self) -> WakeState:
        return WakeState.UNREACHABLE
