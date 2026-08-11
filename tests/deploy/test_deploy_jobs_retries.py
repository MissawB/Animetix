"""Un job qui echoue tard ne doit pas refaire tout le travail deja fait.

Cloud Run relance un job echoue **3 fois** par defaut, et
``deploy_jobs.py`` ne passait aucun ``--max-retries``. Mesure du 2026-08-11 :
``animetix-maintenance-mlops`` se faisait tuer par l'OOM killer chaque nuit
(signal 9), donc 4 tentatives completes. Maintenant que la carte du monde est
generee en premiere etape (cf. ``tests/pipeline_logic/
test_maintenance_workflow_order.py``), ces relances la regenereraient 4 fois
par nuit -- or son partitionnement enchaine **un appel LLM par communaute**.

Le manifeste peut donc plafonner les relances, job par job. Les jobs qui ne
declarent rien gardent le defaut de Cloud Run : ce reglage ne doit pas changer
silencieusement pour tout le monde.
"""

import importlib.util
import pathlib

import yaml

ROOT = pathlib.Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "deploy" / "gcp" / "deploy_jobs.py"


def _load_deploy_jobs():
    spec = importlib.util.spec_from_file_location("deploy_jobs_retries_test", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _jobs():
    data = yaml.safe_load(
        (ROOT / "deploy" / "deployments.yaml").read_text(encoding="utf-8")
    )
    return data["gcp_services"]["jobs"]["items"]


def test_declared_retry_cap_reaches_gcloud():
    module = _load_deploy_jobs()
    assert module.job_retry_args({"name": "x", "max_retries": 0}) == ["--max-retries=0"]
    assert module.job_retry_args({"name": "x", "max_retries": 2}) == ["--max-retries=2"]


def test_job_without_declared_cap_keeps_cloud_run_default():
    module = _load_deploy_jobs()
    assert (
        module.job_retry_args({"name": "x"}) == []
    ), "sans declaration explicite, ne pas toucher au comportement par defaut"


def test_maintenance_mlops_does_not_retry():
    """Ce job meurt sur OOM : le relancer refait la carte, pas le reste."""
    job = next((j for j in _jobs() if j["name"] == "animetix-maintenance-mlops"), None)
    assert job is not None, "maintenance job is not defined"
    assert job.get("max_retries") == 0, (
        "une relance regenererait la carte du monde (un appel LLM par "
        "communaute) sans faire aboutir les etapes qui provoquent l'OOM"
    )
