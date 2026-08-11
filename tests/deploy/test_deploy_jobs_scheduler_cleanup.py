"""Déplanifier un job dans ``deployments.yaml`` doit réellement l'arrêter.

``deploy_jobs.py`` traitait ``schedule: ""`` en sautant simplement Cloud
Scheduler (``continue``). Un job déjà déclenché gardait donc son
``<job>-trigger`` vivant : le manifeste disait "à la demande" et la tâche
continuait de tourner en prod, sans que rien ne le signale. C'est exactement
le piège rencontré le 2026-08-11 en déplanifiant ``animetix-data-ingestion``,
dont les 4 h de GPU nocturnes seraient reparties malgré le manifeste.

Le manifeste est la source de vérité : sans planification, pas de déclencheur.
"""

import importlib.util
import pathlib
import types

ROOT = pathlib.Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "deploy" / "gcp" / "deploy_jobs.py"


def _load_deploy_jobs():
    spec = importlib.util.spec_from_file_location("deploy_jobs_under_test", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class GcloudRecorder:
    """Remplace ``run_command`` : enregistre les appels, simule le describe."""

    def __init__(self, trigger_exists):
        self.calls = []
        self._trigger_exists = trigger_exists

    def __call__(self, cmd_args, check=True):
        self.calls.append(list(cmd_args))
        if "describe" in cmd_args:
            returncode = 0 if self._trigger_exists else 1
        else:
            returncode = 0
        return types.SimpleNamespace(returncode=returncode, stdout="", stderr="")

    def deletions(self):
        return [c for c in self.calls if "delete" in c]


def test_unscheduled_job_deletes_its_stale_trigger():
    module = _load_deploy_jobs()
    recorder = GcloudRecorder(trigger_exists=True)
    module.run_command = recorder

    module.delete_stale_scheduler_trigger(
        "animetix-data-ingestion", "europe-west1", "animetix"
    )

    deletions = recorder.deletions()
    assert len(deletions) == 1, f"attendu une suppression, obtenu {recorder.calls}"
    command = deletions[0]
    assert "scheduler" in command and "jobs" in command
    assert "animetix-data-ingestion-trigger" in command
    assert "--location=europe-west1" in command
    assert "--project=animetix" in command
    # Sans --quiet, gcloud attend une confirmation : le deploiement se figerait.
    assert "--quiet" in command


def test_unscheduled_job_without_trigger_deletes_nothing():
    module = _load_deploy_jobs()
    recorder = GcloudRecorder(trigger_exists=False)
    module.run_command = recorder

    module.delete_stale_scheduler_trigger(
        "animetix-build-character-index", "europe-west1", "animetix"
    )

    assert (
        recorder.deletions() == []
    ), "aucun declencheur a supprimer : la suppression ne doit pas etre tentee"
