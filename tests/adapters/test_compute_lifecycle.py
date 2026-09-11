"""Cycle de vie de la VM Suwayomi : traduction du statut Compute en état affichable.

Aucun appel réseau : le client Compute est un double injecté. L'API `discovery`
rend des dictionnaires, donc le double en rend aussi — un double qui rendrait
des objets ne prouverait rien sur le vrai client.
"""

import datetime as dt

import pytest
from adapters.infrastructure.gce_lifecycle_adapter import GceLifecycleAdapter
from adapters.infrastructure.null_lifecycle_adapter import NullLifecycleAdapter
from core.ports.compute_lifecycle_port import WakeState, machine_state

NOW = dt.datetime(2026, 8, 25, 12, 0, 0, tzinfo=dt.timezone.utc)


class _Call:
    def __init__(self, result, error):
        self._result = result
        self._error = error

    def execute(self):
        if self._error:
            raise self._error
        return self._result


class FakeInstances:
    """Imite `service.instances()` de google-api-python-client.

    Chaque appel rend un objet portant `.execute()`, comme le vrai client.
    `start_calls` compte les démarrages : c'est ce que les tests d'autorisation
    inspectent pour prouver qu'un anonyme ne déclenche rien.
    """

    def __init__(self, describe=None, get_error=None, start_error=None):
        self._describe = describe or {}
        self._get_error = get_error
        self._start_error = start_error
        self.start_calls = []

    def get(self, **kwargs):
        return _Call(self._describe, self._get_error)

    def start(self, **kwargs):
        self.start_calls.append(kwargs)
        return _Call({"status": "RUNNING"}, self._start_error)


class FakeZoneOperations:
    """Imite `service.zoneOperations()` de google-api-python-client.

    `list_calls` compte les lectures : c'est ce qui prouve que `peek` n'en fait
    aucune, et donc qu'un visiteur anonyme ne coute pas un appel d'API de plus
    a chaque sondage public.
    """

    def __init__(self, items=None, list_error=None):
        self._items = items or []
        self._list_error = list_error
        self.list_calls = []

    def list(self, **kwargs):
        self.list_calls.append(kwargs)
        return _Call({"items": list(self._items)}, self._list_error)


class FakeService:
    def __init__(self, instances, operations=None):
        self._instances = instances
        self._operations = (
            operations if operations is not None else FakeZoneOperations()
        )

    def instances(self):
        return self._instances

    def zoneOperations(self):  # noqa: N802 - nom impose par l'API Google
        return self._operations


def adapter(instances, now=NOW, operations=None):
    return GceLifecycleAdapter(
        client=FakeService(instances, operations), now=lambda: now
    )


CAPACITY = "ZONE_RESOURCE_POOL_EXHAUSTED"


def start_op(*, error_code=None, end_time="2026-08-25T11:58:00.000+00:00"):
    """Une operation `start` telle que l'API Compute la rend."""
    op = {"operationType": "start", "status": "DONE", "endTime": end_time}
    if error_code:
        op["error"] = {"errors": [{"code": error_code}]}
    return op


@pytest.mark.parametrize(
    "status,expected",
    [
        ("RUNNING", WakeState.RUNNING),
        ("TERMINATED", WakeState.ASLEEP),
        ("PROVISIONING", WakeState.STARTING),
        ("STAGING", WakeState.STARTING),
        # STOPPING rend STARTING volontairement : la machine redescend, un
        # `start` échouerait, mais le front doit patienter et repasser — au
        # prochain sondage elle sera TERMINATED et sera relancée.
        ("STOPPING", WakeState.STARTING),
        ("SUSPENDED", WakeState.STARTING),
        ("REPAIRING", WakeState.STARTING),
        ("", WakeState.UNREACHABLE),
        ("UNE_NOUVEAUTE_GOOGLE", WakeState.UNREACHABLE),
    ],
)
def test_machine_state_traduit_chaque_statut(status, expected):
    assert machine_state(status) is expected


def test_peek_ne_demarre_jamais_rien():
    """`peek` sert l'endpoint public : un effet de bord ici offrirait à
    n'importe quel visiteur le droit d'allumer une VM."""
    instances = FakeInstances({"status": "TERMINATED"})
    assert adapter(instances).peek() is WakeState.ASLEEP
    assert instances.start_calls == []


def test_ensure_awake_demarre_une_machine_eteinte():
    instances = FakeInstances({"status": "TERMINATED"})
    assert adapter(instances).ensure_awake() is WakeState.STARTING
    assert len(instances.start_calls) == 1


def test_ensure_awake_ne_redemarre_pas_une_machine_qui_monte():
    instances = FakeInstances({"status": "STAGING"})
    assert adapter(instances).ensure_awake() is WakeState.STARTING
    assert instances.start_calls == []


def test_machine_allumee_recemment_est_en_demarrage_pas_en_panne():
    """VM RUNNING mais Suwayomi muet : c'est la JVM qui monte. Annoncer une
    panne ici ferait abandonner le front pendant le démarrage normal."""
    instances = FakeInstances(
        {
            "status": "RUNNING",
            "lastStartTimestamp": "2026-08-25T11:59:00.000+00:00",  # 60 s
        }
    )
    assert adapter(instances).ensure_awake() is WakeState.STARTING


def test_machine_allumee_depuis_longtemps_et_muette_est_une_panne():
    """Au-delà de la fenêtre de démarrage, un silence est une vraie panne :
    laisser le front tourner indéfiniment masquerait l'incident."""
    instances = FakeInstances(
        {
            "status": "RUNNING",
            "lastStartTimestamp": "2026-08-25T10:00:00.000+00:00",  # 2 h
        }
    )
    assert adapter(instances).ensure_awake() is WakeState.UNREACHABLE


def test_horodatage_absent_laisse_sa_chance_au_demarrage():
    instances = FakeInstances({"status": "RUNNING"})
    assert adapter(instances).ensure_awake() is WakeState.STARTING


def test_api_illisible_rend_unreachable_sans_lever():
    """Une panne d'API Compute ne doit pas transformer un 503 explicite en 500."""
    instances = FakeInstances(get_error=RuntimeError("permission denied"))
    assert adapter(instances).peek() is WakeState.UNREACHABLE
    assert adapter(instances).ensure_awake() is WakeState.UNREACHABLE


def test_null_adapter_ne_pretend_jamais_qu_une_machine_demarre():
    """En local il n'y a aucune machine à réveiller. Rendre STARTING ferait
    tourner la reprise du front sur un serveur que personne n'allumera."""
    null = NullLifecycleAdapter()
    assert null.peek() is WakeState.UNREACHABLE
    assert null.ensure_awake() is WakeState.UNREACHABLE


# --- Penurie de capacite zonale -------------------------------------------
#
# Mesure du 2026-09-11 en production : trois `start` en soixante secondes, tous
# refuses par ZONE_RESOURCE_POOL_EXHAUSTED, pendant que le front affichait
# « demarrage en cours ». L'operation Compute etant ASYNCHRONE, l'appel HTTP
# reussit et l'echec n'arrive qu'ensuite : il faut donc le lire dans
# l'historique des operations, pas dans la reponse du `start`.


def test_penurie_de_capacite_recente_ne_relance_pas_de_demarrage():
    """Reessayer aussitot echouerait a l'identique et martelerait l'API."""
    instances = FakeInstances({"status": "TERMINATED"})
    ops = FakeZoneOperations([start_op(error_code=CAPACITY)])
    assert (
        adapter(instances, operations=ops).ensure_awake()
        is WakeState.CAPACITY_UNAVAILABLE
    )
    assert instances.start_calls == []


def test_penurie_ancienne_laisse_retenter_un_demarrage():
    """La capacite zonale se libere. Sans expiration, un seul refus
    condamnerait le reveil jusqu'au prochain deploiement."""
    instances = FakeInstances({"status": "TERMINATED"})
    ops = FakeZoneOperations(
        [start_op(error_code=CAPACITY, end_time="2026-08-25T11:50:00.000+00:00")]
    )
    assert adapter(instances, operations=ops).ensure_awake() is WakeState.STARTING
    assert len(instances.start_calls) == 1


def test_dernier_demarrage_reussi_ne_bloque_pas_le_reveil():
    instances = FakeInstances({"status": "TERMINATED"})
    ops = FakeZoneOperations([start_op()])
    assert adapter(instances, operations=ops).ensure_awake() is WakeState.STARTING
    assert len(instances.start_calls) == 1


def test_echec_sans_rapport_avec_la_capacite_laisse_demarrer():
    """On ne nomme la penurie que lorsqu'elle est certaine : tout autre echec
    garde le comportement d'avant, sinon un message faux en remplacerait un
    autre."""
    instances = FakeInstances({"status": "TERMINATED"})
    ops = FakeZoneOperations([start_op(error_code="QUOTA_EXCEEDED")])
    assert adapter(instances, operations=ops).ensure_awake() is WakeState.STARTING
    assert len(instances.start_calls) == 1


def test_aucune_operation_connue_demarre_normalement():
    instances = FakeInstances({"status": "TERMINATED"})
    assert (
        adapter(instances, operations=FakeZoneOperations([])).ensure_awake()
        is WakeState.STARTING
    )
    assert len(instances.start_calls) == 1


def test_historique_illisible_laisse_demarrer():
    """Une panne de la lecture des operations ne doit jamais transformer un
    reveil possible en refus de service."""
    instances = FakeInstances({"status": "TERMINATED"})
    ops = FakeZoneOperations(list_error=RuntimeError("API en panne"))
    assert adapter(instances, operations=ops).ensure_awake() is WakeState.STARTING
    assert len(instances.start_calls) == 1


def test_peek_ne_lit_pas_l_historique_des_operations():
    """`peek` sert le trafic anonyme : y ajouter un appel d'API le ferait payer
    a chaque sondage public, pour un etat que seul un connecte peut agir."""
    instances = FakeInstances({"status": "TERMINATED"})
    ops = FakeZoneOperations([start_op(error_code=CAPACITY)])
    assert adapter(instances, operations=ops).peek() is WakeState.ASLEEP
    assert ops.list_calls == []
