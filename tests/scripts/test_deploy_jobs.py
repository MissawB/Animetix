import os
from unittest.mock import MagicMock

from scripts.deploy.gcp.deploy_jobs import main


def test_deploy_jobs_main(mocker):
    # Mock run_command in deploy_jobs
    mock_run = mocker.patch("scripts.deploy.gcp.deploy_jobs.run_command")

    # `main()` exige trois valeurs avant de deployer quoi que ce soit :
    # BRAIN_API_URL et LLM_API_URL viennent de `tests/conftest.py`,
    # GUARDRAIL_MODEL_NAME a ete rendue obligatoire par `ff455892` sans y etre
    # ajoutee -- ce test mourait donc en `sys.exit(1)` avant le premier appel.
    # On la pose ICI plutot que dans conftest : une valeur globale rendrait la
    # variable toujours presente et masquerait une absence reelle ailleurs.
    # A defaut d'environnement, `_resolve_url` interroge le service web live,
    # ce qui ajouterait un appel gcloud et fausserait le compte plus bas.
    mocker.patch.dict(os.environ, {"GUARDRAIL_MODEL_NAME": "qwen2.5:7b-instruct"})

    # We want run_command to return a mock response
    mock_response = MagicMock()
    mock_response.returncode = 1  # Force action = create
    mock_run.return_value = mock_response

    # Run main
    main()

    # Assert run_command was called for Cloud Scheduler API enablement
    assert mock_run.call_args_list[0][0][0] == [
        "gcloud",
        "services",
        "enable",
        "cloudscheduler.googleapis.com",
        "--project=animetix",
    ]

    # Derive the expected count from the config so adding a job doesn't break
    # this test: 1 (enable Scheduler API) + 4 calls per SCHEDULED job (describe
    # + deploy run, describe + deploy scheduler) + 3 per ON-DEMAND job
    # (schedule=="" -> describe + deploy run, then the `describe <job>-trigger`
    # of delete_stale_scheduler_trigger, which checks whether a trigger left
    # over from a previous schedule must be torn down; it is followed by a
    # `delete` only when that describe succeeds, which it never does here since
    # the mock forces returncode=1).
    from scripts.deploy.gcp.deploy_jobs import load_config

    jobs = load_config()["gcp_services"]["jobs"]["items"]
    expected_calls = 1 + sum(4 if job.get("schedule") else 3 for job in jobs)
    assert len(mock_run.call_args_list) == expected_calls

    def appel_run_jobs(nom_job, verbe):
        """Retrouve un appel `gcloud run jobs <verbe> <nom_job>` par son contenu.

        Les index absolus dans call_args_list rouillaient silencieusement des
        qu'un appel gcloud etait insere en amont : ils ont fini par designer un
        `describe` la ou le test croyait lire un `create`.
        """
        for call in mock_run.call_args_list:
            args = call[0][0]
            if args[:3] == ["gcloud", "run", "jobs"] and verbe in args:
                if nom_job in args:
                    return args
        raise AssertionError(f"aucun appel `run jobs {verbe}` pour {nom_job}")

    def cablages_scheduler(nom_job):
        """Les appels qui CREENT ou METTENT A JOUR le declencheur d'un job.

        La garde precedente testait `nom_job in call[0][0]`, donc une egalite
        d'element : or Cloud Scheduler ne manipule jamais le nom nu, seulement
        `<job>-trigger`. Elle ne pouvait pas echouer, et une mutation l'a
        confirme le 2026-08-22 (job repasse en planifie -> 1 cablage reellement
        emis, garde verte). On ignore le `describe` de
        delete_stale_scheduler_trigger, qui sert justement a DEBRANCHER.
        """
        return [
            call[0][0]
            for call in mock_run.call_args_list
            if call[0][0][:3] == ["gcloud", "scheduler", "jobs"]
            and ("create" in call[0][0] or "update" in call[0][0])
            and any(a.startswith(nom_job) for a in call[0][0])
        ]

    # Check details of specific jobs
    # animetix-sync-catalog
    describe_catalog_job = appel_run_jobs("animetix-sync-catalog", "describe")
    assert "animetix-sync-catalog" in describe_catalog_job
    assert "describe" in describe_catalog_job

    deploy_catalog_job = appel_run_jobs("animetix-sync-catalog", "create")
    assert "animetix-sync-catalog" in deploy_catalog_job
    assert "create" in deploy_catalog_job
    assert "--args=backend/api/manage.py,sync_catalog" in deploy_catalog_job
    assert "--memory=2Gi" in deploy_catalog_job
    assert "--cpu=1" in deploy_catalog_job

    # animetix-maintenance-mlops
    deploy_maintenance_job = appel_run_jobs("animetix-maintenance-mlops", "create")
    assert "animetix-maintenance-mlops" in deploy_maintenance_job
    assert (
        "--args=backend/api/manage.py,run_scheduled_task,daily-maintenance-mlops"
        in deploy_maintenance_job
    )
    assert "--memory=4Gi" in deploy_maintenance_job
    assert "--cpu=2" in deploy_maintenance_job

    # animetix-generate-drift-baselines: the 9th (last) job, on-demand only
    # (schedule=None). It must be created but never wired up to Cloud Scheduler.
    deploy_drift_job = appel_run_jobs("animetix-generate-drift-baselines", "create")
    assert "animetix-generate-drift-baselines" in deploy_drift_job
    assert "create" in deploy_drift_job

    assert cablages_scheduler("animetix-generate-drift-baselines") == []

    # animetix-build-character-index: the 10th job, on-demand only, wiring the
    # phase-2 character-index backfill. Created, never scheduled.
    deploy_char_job = appel_run_jobs("animetix-build-character-index", "create")
    assert "animetix-build-character-index" in deploy_char_job
    assert "create" in deploy_char_job
    assert (
        "--args=backend/api/manage.py,build_visual_index,--target,character"
        in deploy_char_job
    )
    assert cablages_scheduler("animetix-build-character-index") == []
