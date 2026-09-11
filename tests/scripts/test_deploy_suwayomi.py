"""Zone et gabarit de la VM Suwayomi passes en argument, et garde du disque.

Deux penuries de capacite en dix-sept jours (`europe-west9-a` le 2026-08-25,
`europe-west9-b` le 2026-09-11) : changer de zone ou de gabarit doit etre une
ligne de commande, pas une edition du script. Mais le disque est ZONAL, et un
`disks create` dans une autre zone ne dit pas « already exists » : il cree un
disque neuf et vide. D'ou la garde.

Aucun appel gcloud : `run` et `disk_zones` sont doubles.
"""

import pytest

from scripts.deploy.gcp import deploy_suwayomi as mod


@pytest.fixture
def restore_config():
    """`configure` reassigne des globales : on les remet apres chaque test,
    sinon l'ordre des tests deciderait de la zone vue par les suivants."""
    zone, machine_type = mod.ZONE, mod.MACHINE_TYPE
    yield
    mod.ZONE, mod.MACHINE_TYPE = zone, machine_type


def test_les_defauts_restent_ceux_mesures(restore_config):
    cmd = mod.instance_command("10.200.0.3")
    assert "--zone=europe-west9-c" in cmd
    assert "--machine-type=e2-medium" in cmd


def test_la_zone_et_le_gabarit_se_passent_en_argument(restore_config):
    mod.configure(zone="europe-west9-c", machine_type="e2-standard-2")
    cmd = mod.instance_command("10.200.0.3")
    assert "--zone=europe-west9-c" in cmd
    assert "--machine-type=e2-standard-2" in cmd


def test_le_diagnostic_regarde_la_zone_demandee(restore_config):
    """La table des verifications etait un dict construit a l'IMPORT : une zone
    passee en argument n'y arrivait jamais, et `--check --zone=c` aurait dit
    « instance manquante » en regardant b. Elle doit s'evaluer a l'appel."""
    mod.configure(zone="europe-west9-c")
    assert "--zone=europe-west9-c" in mod.checks()["instance"]
    assert "--zone=europe-west9-c" in mod.checks()["disque de données"]


def test_configure_sans_argument_ne_change_rien(restore_config):
    mod.configure(zone=None, machine_type=None)
    assert mod.ZONE == "europe-west9-c"
    assert mod.MACHINE_TYPE == "e2-medium"


@pytest.mark.parametrize(
    "found,target,expected",
    [
        # Premiere installation : aucun disque, rien a proteger.
        ([], "europe-west9-c", None),
        # Le disque est deja la ou l'on va : tout va bien.
        (["europe-west9-c"], "europe-west9-c", None),
        # Le disque est ailleurs : c'est LA situation qui creerait un disque vide.
        (["europe-west9-b"], "europe-west9-c", "europe-west9-b"),
        # Demenagement en cours : la copie est en place ET l'ancien disque est
        # garde jusqu'a ce que la nouvelle VM soit prouvee. On est dans la bonne
        # zone, `disks create` dira « already exists » : rien a refuser.
        (["europe-west9-b", "europe-west9-c"], "europe-west9-c", None),
    ],
)
def test_foreign_disk_zone(found, target, expected):
    assert mod.foreign_disk_zone(found, target) == expected


def test_un_disque_dans_une_autre_zone_bloque_apply(restore_config, mocker):
    """Le refus doit arriver AVANT la premiere creation : une fois le pare-feu
    ou le disque vide crees, le mal est fait."""
    mod.configure(zone="europe-west9-b")
    mocker.patch.object(mod, "disk_zones", return_value=["europe-west9-c"])
    run = mocker.patch.object(mod, "run")

    with pytest.raises(SystemExit) as exc:
        mod.apply()

    assert exc.value.code == 2
    run.assert_not_called()


def test_un_disque_dans_la_zone_cible_laisse_apply_travailler(restore_config, mocker):
    mod.configure(zone="europe-west9-b")
    mocker.patch.object(mod, "disk_zones", return_value=["europe-west9-b"])
    run = mocker.patch.object(mod, "run")
    run.return_value.stdout = "10.200.0.3"
    mocker.patch.object(mod, "create_tolerating_existing")

    assert mod.apply() == 0
    assert run.called


def test_disk_zones_nettoie_le_retour_chariot_de_gcloud_windows(mocker):
    """Sous Windows, `--format=value` finit par un CR : sans nettoyage la zone
    « europe-west9-b\r » ne serait jamais egale a la cible, et la garde
    refuserait meme la bonne zone."""
    fake = mocker.patch.object(mod, "run")
    fake.return_value.stdout = "europe-west9-b\r\n"
    assert mod.disk_zones() == ["europe-west9-b"]


def test_le_motif_d_exclusion_du_rsync_ne_contient_aucun_tube():
    """`gsutil` est resolu vers `gsutil.CMD` sous Windows, donc lance PAR
    cmd.exe, qui lit `|` comme un tube et casse la commande. Consequence
    mesuree le 2026-09-11 : le rsync echouait depuis le 25 aout sans que
    personne ne le voie, et une VM neuve s'est amorcee depuis un bucket
    perime, sans le contournement Cloudflare branche le 26."""
    pattern = mod.RSYNC_CMD[mod.RSYNC_CMD.index("-x") + 1]
    assert "|" not in pattern
