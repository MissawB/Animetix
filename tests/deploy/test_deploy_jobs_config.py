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


def test_daily_ingestion_is_unscheduled_until_it_can_persist():
    """Le raffinage nocturne ne produisait RIEN, en brulant 4 h de GPU.

    Mesure du 2026-08-11 sur les logs des 1er au 3 aout. `run_refinement()`
    sauvegarde tous les 10 personnages dans `backend/data/processed/`, un
    repertoire qu'aucune etape ne cree (`ingest_characters` fait son
    `os.makedirs`, pas `refine_characters`) : la sauvegarde levait
    FileNotFoundError ~50 s apres le demarrage. `run_daily_ingestion_workflow`
    avale l'exception, le job tourne jusqu'au timeout d'une heure, et Cloud Run
    relance -- 4 tentatives par nuit, toutes journalisant le meme
    "Raffinement LLM de 3000 personnages", le compte ne descendant jamais.

    Deux defauts de fond interdisent de se contenter d'un `makedirs` : le
    chemin est faux d'un niveau (`BASE_DIR` vaut `<repo>/backend` alors que les
    donnees vivent a la racine, `data/processed/`, et que c'est `/app/data`
    que le Dockerfile cree), et le disque d'un job Cloud Run est ephemere --
    rien ne renvoie le resultat vers gs://animetix-deploy-assets.

    Ce job reste donc a la demande tant qu'il n'a pas de destination
    persistante. Le rebrancher sans cela rallume ~110 $/mois de GPU pour zero
    resultat.
    """
    # 2026-09-07 : le job est RETIRE, du manifeste comme de la prod (job et
    # trigger supprimes). `schedule: ""` n'avait jamais ete applique -- le
    # trigger tournait ENABLED a 03:00, 4 h 01 et 4 h 02 mesurees les 5 et 6
    # septembre. Les fichiers qu'il pretendait produire vivent dans le bucket
    # (dates du 22 juin) ; son seul effet durable, vectoriser, n'a jamais eu
    # lieu : les 14 collections textuelles de prod sont vides. Vectoriser est
    # desormais un job A LA DEMANDE depuis la base, comme build-character-index.
    names = [j["name"] for j in _jobs()]
    assert "animetix-data-ingestion" not in names, (
        "le job nocturne d'ingestion est retire : le redeclarer le recreerait "
        "au prochain deploy_jobs.py, avec son trigger et ses 4 h de GPU par nuit"
    )


def test_text_index_is_an_on_demand_job_from_the_database():
    """Le remplacant du nocturne : vectoriser depuis MediaItem, a la demande,
    comme build-character-index. Sans planification -- ~45 000 fiches sur
    CPU en quelques minutes, a relancer quand le catalogue change, pas
    chaque nuit pour re-ecrire ce qui n'a pas bouge."""
    job = next((j for j in _jobs() if j["name"] == "animetix-build-text-index"), None)
    assert job is not None, "le job d'index textuel n'est pas declare"
    assert job["schedule"] == ""
    assert "build_text_index" in job["args"]
    assert "--target,all" in job["args"]


def test_health_monitoring_runs_once_a_day():
    """La surveillance horaire réveillait un L4 24 fois par jour.

    ``run_hourly_monitoring_workflow`` appelle ``monitor_inference_health()``,
    qui envoie un vrai ``POST /generate`` au brain (prompt "ping"). Mesuré le
    2026-08-11 : chaque appel démarrait une instance GPU, chargeait deux
    modèles Ollama et restait facturée ~5 min 30 s — soit ~2,2 h de L4 par
    jour uniquement pour un test de vivacité. D'où l'exigence : une fois par
    jour, jamais à l'heure.

    L'heure choisie (04:00 Europe/Paris) visait au départ la fenêtre où le
    batch nocturne tenait déjà le GPU allumé. Cette fenêtre a disparu avec la
    déplanification de `animetix-data-ingestion` (voir le test au-dessus), donc
    l'heure exacte n'est plus qu'une convention : la sonde paie désormais son
    propre démarrage, soit ~5 min 30 s de L4 par jour. On ne verrouille donc
    plus que la cadence, seule chose qui porte le coût.
    """
    job = next((j for j in _jobs() if j["name"] == "animetix-health-monitoring"), None)
    assert job is not None, "health monitoring job is not defined"

    minute, hour, day_of_month, month, day_of_week = job["schedule"].split()
    assert (day_of_month, month, day_of_week) == ("*", "*", "*"), job["schedule"]
    assert hour.isdigit(), f"doit tourner a une heure fixe, pas {hour!r}"
    assert minute.isdigit(), job["schedule"]


def test_character_index_build_is_wired_on_demand():
    job = next(
        (j for j in _jobs() if j["name"] == "animetix-build-character-index"), None
    )
    assert job is not None, "character index build job is not defined"
    assert job["args"] == "backend/api/manage.py,build_visual_index,--target,character"
    # A ~35k-portrait one-shot backfill must be on-demand, never scheduled.
    assert job["schedule"] == ""
