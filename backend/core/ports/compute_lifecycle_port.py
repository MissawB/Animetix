"""Cycle de vie de la machine qui héberge Suwayomi.

Ce port ignore tout de Suwayomi, et l'adaptateur Suwayomi ignore tout de GCE :
c'est la couche vue qui les rapproche. Les garder séparés permet de tester la
traduction des statuts sans rien savoir du manga, et inversement.
"""

from abc import ABC, abstractmethod
from enum import Enum


class WakeState(str, Enum):
    """État tel que le front doit l'afficher.

    Hérite de `str` pour être sérialisable tel quel par DRF.
    """

    RUNNING = "running"
    STARTING = "starting"
    ASLEEP = "asleep"
    UNREACHABLE = "unreachable"
    # Jamais rendu par `machine_state` : ce n'est pas un statut de machine mais
    # le verdict d'une tentative de demarrage refusee par la zone. La machine,
    # elle, est bel et bien TERMINATED. Un etat distinct d'`UNREACHABLE` parce
    # qu'il appelle un autre geste : revenir plus tard, et non signaler une
    # panne.
    CAPACITY_UNAVAILABLE = "capacity_unavailable"


# `STOPPING` est rangé ici à dessein : la machine redescend et un `start`
# échouerait, mais l'attitude correcte du client est d'attendre et de repasser.
# Au sondage suivant elle sera `TERMINATED`, donc réveillable.
_STARTING_STATUSES = frozenset(
    {"PROVISIONING", "STAGING", "STOPPING", "SUSPENDING", "SUSPENDED", "REPAIRING"}
)


def machine_state(status: str) -> WakeState:
    """Statut Compute → état exposé. Fonction pure : la table de test EST la spec.

    Tout statut inconnu (Google en ajoute) rend `UNREACHABLE` plutôt que de
    lever : un statut nouveau ne doit pas transformer un 503 en 500.
    """
    if status == "RUNNING":
        return WakeState.RUNNING
    if status == "TERMINATED":
        return WakeState.ASLEEP
    if status in _STARTING_STATUSES:
        return WakeState.STARTING
    return WakeState.UNREACHABLE


class ComputeLifecyclePort(ABC):
    def manages_machine(self) -> bool:
        """Y a-t-il une machine à piloter ?

        `False` quand il n'y en a aucune — développement local, CI. L'appelant
        doit alors procéder SANS réveil : là où rien n'est piloté, Suwayomi est
        joignable ou non, et c'est l'appel à la source qui le dira.

        Sans cette distinction, un lot de fond confondrait « aucune machine à
        réveiller » avec « la machine est en panne » et refuserait de travailler
        en local, alors qu'un Suwayomi tourne peut-être juste à côté.

        Volontairement NON abstraite : piloter est le cas courant, et un
        adaptateur qui n'en dit rien est présumé le faire.
        """
        return True

    @abstractmethod
    def peek(self) -> WakeState:
        """État courant, SANS effet de bord. Ne démarre jamais rien."""

    @abstractmethod
    def ensure_awake(self) -> WakeState:
        """Démarre la machine si elle est éteinte.

        Appelée uniquement quand Suwayomi n'a PAS répondu. Ne bloque jamais sur
        l'opération de démarrage : elle dure une minute, la requête HTTP non.
        """
