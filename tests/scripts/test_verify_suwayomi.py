"""La sonde Suwayomi regarde la zone que le web utilise, pas une constante.

Le 2026-09-11 la VM a demenage de `europe-west9-b` a `-c` ; la sonde, zone
codee en dur, a alors decrit une instance inexistante et plante. Une
verification qui ne suit pas la production ne verifie rien.

Aucun appel gcloud : la lecture de l'environnement du web est doublee.
"""

import pytest

from scripts.verify import verify_suwayomi as mod


@pytest.fixture
def restore_zone():
    zone = mod.ZONE
    yield
    mod.ZONE = zone


@pytest.mark.parametrize(
    "env,expected",
    [
        ([{"name": "SUWAYOMI_GCE_ZONE", "value": "europe-west9-c"}], "europe-west9-c"),
        # Variable absente : le web ne pilote aucune machine, ou n'est pas cable.
        ([{"name": "AUTRE", "value": "x"}], None),
        ([], None),
        # Secret monte sans `value` : ne doit pas lever.
        ([{"name": "SUWAYOMI_PASSWORD", "valueFrom": {}}], None),
    ],
)
def test_zone_from_web_env(env, expected):
    assert mod.zone_from_web_env(env) == expected


def test_la_zone_explicite_gagne(restore_zone, mocker):
    read = mocker.patch.object(mod, "web_env", return_value=[])
    mod.configure(zone="europe-west9-a")
    assert mod.ZONE == "europe-west9-a"
    # Pas de lecture inutile quand l'operateur a choisi.
    read.assert_not_called()


def test_sans_zone_explicite_on_suit_le_web(restore_zone, mocker):
    mocker.patch.object(
        mod,
        "web_env",
        return_value=[{"name": "SUWAYOMI_GCE_ZONE", "value": "europe-west9-c"}],
    )
    mod.configure(zone=None)
    assert mod.ZONE == "europe-west9-c"


def test_web_illisible_garde_le_defaut(restore_zone, mocker):
    """Une panne de lecture ne doit pas empecher la sonde de tourner : on
    retombe sur le defaut, et on le DIT (c'est `show_status` qui l'affiche)."""
    mocker.patch.object(mod, "web_env", side_effect=RuntimeError("gcloud absent"))
    mod.configure(zone=None)
    assert mod.ZONE == "europe-west9-c"


def test_instance_status_interroge_la_zone_configuree(restore_zone, mocker):
    mod.configure(zone="europe-west9-c")
    run = mocker.patch.object(mod.subprocess, "run")
    run.return_value.stdout = "RUNNING\r\n"
    assert mod.instance_status() == "RUNNING"
    assert "--zone=europe-west9-c" in run.call_args[0][0]
