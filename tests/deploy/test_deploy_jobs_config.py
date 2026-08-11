"""The Cloud Run Jobs config (``deploy/deployments.yaml`` ->
``gcp_services.jobs.items``) is consumed by ``scripts/deploy/gcp/deploy_jobs.py``,
which indexes ``job['name']``, ``job['args']``, ``job['memory']`` and
``job['cpu']`` (and ``job.get('timeout'/'schedule')``). A job missing a required
key raises ``KeyError`` at deploy time — in prod. Pin the contract here so a
malformed entry fails in CI instead.
"""

import pathlib

import yaml

ROOT = pathlib.Path(__file__).resolve().parents[2]


def _jobs():
    data = yaml.safe_load(
        (ROOT / "deploy" / "deployments.yaml").read_text(encoding="utf-8")
    )
    return data["gcp_services"]["jobs"]["items"]


def test_every_job_has_the_keys_deploy_jobs_indexes():
    for job in _jobs():
        for key in ("name", "args", "memory", "cpu"):
            assert key in job, f"job {job.get('name')!r} missing required key {key!r}"
        # deploy_jobs runs `--command=python --args=<args>`, so the first arg
        # must be the manage.py entrypoint.
        assert job["args"].split(",")[0].endswith("manage.py"), job["args"]


def test_health_monitoring_runs_once_a_day_inside_the_gpu_warm_window():
    """La surveillance horaire réveillait un L4 24 fois par jour.

    ``run_hourly_monitoring_workflow`` appelle ``monitor_inference_health()``,
    qui envoie un vrai ``POST /generate`` au brain (prompt "ping"). Mesuré le
    2026-08-11 : chaque appel démarrait une instance GPU, chargeait deux
    modèles Ollama et restait facturée ~5 min 30 s — soit ~2,2 h de L4 par
    jour uniquement pour un test de vivacité.

    Deux exigences, donc : une fois par jour, et **dans la fenêtre où le batch
    nocturne tient déjà le GPU allumé** (03:00-06:00 Europe/Paris, mesuré dans
    les logs), pour que la sonde ne coûte quasiment aucun GPU supplémentaire.
    Le fuseau des schedulers est Europe/Paris (`deploy_jobs.py`).
    """
    job = next((j for j in _jobs() if j["name"] == "animetix-health-monitoring"), None)
    assert job is not None, "health monitoring job is not defined"

    minute, hour, day_of_month, month, day_of_week = job["schedule"].split()
    assert (day_of_month, month, day_of_week) == ("*", "*", "*"), job["schedule"]
    assert hour.isdigit(), f"doit tourner a une heure fixe, pas {hour!r}"
    assert 3 <= int(hour) < 6, (
        f"{job['schedule']!r} tombe hors de la fenetre chaude 03:00-06:00 : "
        "la sonde paierait un demarrage de GPU a elle seule"
    )
    assert minute.isdigit(), job["schedule"]


def test_character_index_build_is_wired_on_demand():
    job = next(
        (j for j in _jobs() if j["name"] == "animetix-build-character-index"), None
    )
    assert job is not None, "character index build job is not defined"
    assert job["args"] == "backend/api/manage.py,build_visual_index,--target,character"
    # A ~35k-portrait one-shot backfill must be on-demand, never scheduled.
    assert job["schedule"] == ""
