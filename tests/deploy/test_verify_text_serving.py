"""Reconstruire l'image brain coupe le texte en prod, et rien ne le dit.

Etat mesure le 2026-09-07 par `gcloud` :

- l'image brain SERVIE date du **2026-08-24**, soit deux jours AVANT
  l'extraction du service de texte (2026-08-26). Elle embarque donc encore
  Ollama, et repond 200 a `/generate` -- 999 fois sur les 7 derniers jours ;
- le paquet `llm` n'existe pas dans Artifact Registry et le service
  `animetix-llm` n'existe pas dans Cloud Run ;
- sur le web ET sur les 9 jobs, `LLM_API_URL` vaut l'URL du **brain**.

Le code actuel, lui, refuse `/generate` et `/moderate` sur l'image brain via
`SERVES_TEXT` (`brain_service.py`, pose seulement par `Dockerfile.llm`).
Reconstruire ou redeployer le brain aujourd'hui coupe donc toute generation de
texte et toute moderation, **sans rien casser de visible** : le deploiement
serait vert et `/health` repondrait, puisque `/health` ne depend pas du texte.

`test_brain_image_serves_a_model.py` ne peut pas attraper ca : il lit des
FICHIERS, et les fichiers sont corrects. Ce qui manque est un fait de
production -- ou pointe reellement `LLM_API_URL`.
"""

import json as _json
from unittest.mock import MagicMock, patch

import pytest

from scripts.deploy.gcp.verify_text_serving import (
    VacuousAuditError,
    find_text_serving_breakages,
)

BRAIN = "https://animetix-brain-zhwkba45ta-ew.a.run.app"
LLM = "https://animetix-llm-zhwkba45ta-ew.a.run.app"


def test_flags_every_workload_whose_text_endpoint_is_the_brain():
    """La situation reelle du 2026-09-07 : le web et les jobs adressent leur
    generation de texte au brain, qui cessera de la servir des le rebuild."""
    breakages = find_text_serving_breakages(
        brain_url=BRAIN,
        workload_llm_urls={"animetix-web": BRAIN, "animetix-sync-catalog": BRAIN},
    )

    assert sorted(breakages) == ["animetix-sync-catalog", "animetix-web"]


def test_passes_when_text_is_served_by_a_distinct_service():
    """L'architecture visee : `LLM_API_URL` designe `animetix-llm`, donc
    reconstruire le brain ne touche pas au texte."""
    breakages = find_text_serving_breakages(
        brain_url=BRAIN,
        workload_llm_urls={"animetix-web": LLM, "animetix-sync-catalog": LLM},
    )

    assert breakages == []


def test_a_trailing_slash_does_not_hide_the_conflict():
    """Cloud Run rend l'URL sans barre finale, mais rien n'empeche une
    configuration d'en poser une. Comparer les chaines telles quelles ferait
    passer le garde pour vert sur exactement le cas qu'il doit attraper."""
    breakages = find_text_serving_breakages(
        brain_url=BRAIN,
        workload_llm_urls={"animetix-web": BRAIN + "/"},
    )

    assert breakages == ["animetix-web"]


def test_refuses_to_conclude_when_no_workload_was_observed():
    """Un audit qui n'a rien observe rend « conforme » sur n'importe quelle
    prod. C'est le mensonge que ce depot a deja paye deux fois."""
    with pytest.raises(VacuousAuditError):
        find_text_serving_breakages(brain_url=BRAIN, workload_llm_urls={})


def test_refuses_to_conclude_without_a_brain_url():
    """Sans URL de brain, toute comparaison est vide et le garde passerait au
    vert en ne mesurant rien."""
    with pytest.raises(VacuousAuditError):
        find_text_serving_breakages(
            brain_url="", workload_llm_urls={"animetix-web": BRAIN}
        )


# --- Lecture des charges reelles -------------------------------------------
#
# Un service et un job Cloud Run n'ont PAS la meme forme JSON : le job insere
# un `template.spec` de plus (`spec.template.spec.template.spec.containers`).
# Se tromper de profondeur rend `None` en silence -- le garde ne verrait alors
# aucune charge, et un audit qui n'observe rien est exactement ce que
# `VacuousAuditError` existe pour refuser.

SERVICE_JSON = {
    "spec": {
        "template": {
            "spec": {
                "containers": [
                    {
                        "image": "…/web:latest",
                        "env": [
                            {"name": "BRAIN_API_URL", "value": BRAIN},
                            {"name": "LLM_API_URL", "value": BRAIN},
                            {
                                "name": "LLM_API_KEY",
                                "valueFrom": {
                                    "secretKeyRef": {
                                        "name": "LLM_API_KEY",
                                        "key": "latest",
                                    }
                                },
                            },
                        ],
                    }
                ]
            }
        }
    }
}

JOB_JSON = {
    "spec": {
        "template": {
            "spec": {
                "template": {
                    "spec": {
                        "containers": [
                            {
                                "image": "…/web:latest",
                                "env": [{"name": "LLM_API_URL", "value": LLM}],
                            }
                        ]
                    }
                }
            }
        }
    }
}


def test_reads_the_text_endpoint_of_a_service():
    from scripts.deploy.gcp.verify_text_serving import llm_api_url_of_service

    assert llm_api_url_of_service(SERVICE_JSON) == BRAIN


def test_reads_the_text_endpoint_of_a_job_despite_the_extra_nesting():
    """Le job porte un `template.spec` de plus que le service. Lire a la
    profondeur du service rendrait `None` sans erreur."""
    from scripts.deploy.gcp.verify_text_serving import llm_api_url_of_job

    assert llm_api_url_of_job(JOB_JSON) == LLM


def test_a_secret_backed_endpoint_reads_as_none_not_as_the_secret_name():
    """Une variable montee depuis Secret Manager n'a pas de `value`, mais porte
    un `valueFrom.secretKeyRef.name`. Un lecteur qui se rabattrait dessus
    rendrait « LLM_API_URL » comme si c'etait une URL -- une chaine qui ne
    ressemble a aucun service, donc jamais egale au brain : le garde passerait
    au vert en croyant avoir mesure."""
    from scripts.deploy.gcp.verify_text_serving import llm_api_url_of_service

    payload = {
        "spec": {
            "template": {
                "spec": {
                    "containers": [
                        {
                            "env": [
                                {
                                    "name": "LLM_API_URL",
                                    "valueFrom": {
                                        "secretKeyRef": {
                                            "name": "LLM_API_URL",
                                            "key": "latest",
                                        }
                                    },
                                }
                            ]
                        }
                    ]
                }
            }
        }
    }

    assert llm_api_url_of_service(payload) is None


def test_a_workload_without_any_text_endpoint_reads_as_none():
    """Une charge sans `LLM_API_URL` n'est pas une infraction : elle ne genere
    pas de texte. La confondre avec une infraction rendrait le garde criard,
    donc ignore."""
    from scripts.deploy.gcp.verify_text_serving import llm_api_url_of_service

    assert (
        llm_api_url_of_service({"spec": {"template": {"spec": {"containers": [{}]}}}})
        is None
    )


# --- Le garde doit reellement s'executer -----------------------------------
#
# Un garde que rien n'appelle ne protege rien. Celui-ci doit arreter le
# deploiement AVANT `gcloud builds submit` : la construction de l'image brain
# dure ~2 h et se paie, et laisser aller le build pour echouer apres serait
# payer pour apprendre ce qu'on savait deja.


def _fake_gcloud(brain_url, web_llm_url):
    """Repond comme `gcloud` : l'URL du brain en texte, le service web en JSON."""

    def run(cmd, *args, **kwargs):
        joined = " ".join(cmd)
        if "--format=json" in joined:
            payload = dict(SERVICE_JSON)
            payload["spec"]["template"]["spec"]["containers"][0]["env"] = [
                {"name": "LLM_API_URL", "value": web_llm_url}
            ]
            return MagicMock(returncode=0, stdout=_json.dumps(payload), stderr="")
        return MagicMock(returncode=0, stdout=brain_url + "\n", stderr="")

    return run


@patch("subprocess.run")
def test_deploying_the_brain_aborts_before_building_when_it_would_kill_text(mock_run):
    """Le cas reel du 2026-09-07 : `LLM_API_URL` vise le brain. Reconstruire
    l'image lui retire `SERVES_TEXT`, donc coupe `/generate` et `/moderate`."""
    from scripts.deploy.gcp.deploy_brain import main

    mock_run.side_effect = _fake_gcloud(BRAIN, BRAIN)

    with pytest.raises(SystemExit) as exit_info:
        main()

    assert exit_info.value.code != 0
    issued = [" ".join(call[0][0]) for call in mock_run.call_args_list]
    assert not any("builds submit" in c for c in issued), (
        "le garde doit arreter AVANT la construction : ~2 h de build payees "
        "pour rien, et une prod cassee a l'arrivee"
    )


@patch("subprocess.run")
def test_deploying_the_brain_proceeds_when_a_distinct_service_serves_text(mock_run):
    """L'architecture visee : `LLM_API_URL` designe `animetix-llm`. Le garde ne
    doit alors rien bloquer, sinon il rend le brain indeployable pour toujours."""
    from scripts.deploy.gcp.deploy_brain import main

    mock_run.side_effect = _fake_gcloud(BRAIN, LLM)

    main()

    issued = [" ".join(call[0][0]) for call in mock_run.call_args_list]
    assert any("builds submit" in c for c in issued)


def test_the_deploy_script_still_runs_when_launched_by_path():
    """`python scripts/deploy/gcp/deploy_brain.py` met le REPERTOIRE DU SCRIPT
    en tete de `sys.path`, pas la racine du depot : un `import scripts.deploy…`
    ajoute en tete de fichier casse le lancement reel, alors que toute la suite
    reste verte -- les tests, eux, importent le module.

    C'est arrive en ajoutant le garde ci-dessus (2026-09-07). Le meme
    amorcage existe dans `verify_jobs_env.py`, pour la meme raison.
    """
    import pathlib
    import sys as _sys

    root = pathlib.Path(__file__).resolve().parents[2]
    script = root / "scripts" / "deploy" / "gcp" / "deploy_brain.py"
    code = compile(script.read_text(encoding="utf-8"), str(script), "exec")

    saved_path = list(_sys.path)
    # Sans cette purge, le test est VACUEUX : `scripts.deploy.gcp.*` est deja
    # dans `sys.modules` (les tests au-dessus l'ont importe), donc l'import
    # reussit depuis le cache quel que soit `sys.path`. Verifie par mutation :
    # sans purge, le test passe meme quand le script est casse.
    saved_modules = {
        name: module
        for name, module in _sys.modules.items()
        if name == "scripts" or name.startswith("scripts.")
    }
    for name in saved_modules:
        del _sys.modules[name]

    _sys.path[:] = [str(script.parent)] + [
        entry for entry in saved_path if entry not in (str(root), "")
    ]
    try:
        # `__name__` different de "__main__" : on execute les imports du
        # module, pas `main()`.
        exec(code, {"__name__": "pas_main", "__file__": str(script)})
    finally:
        _sys.path[:] = saved_path
        _sys.modules.update(saved_modules)


# --- Le chemin de deploiement REEL est la CI, pas le script -----------------
#
# `.github/workflows/ci.yml` (job `deploy-brain-to-prod`) n'appelle PAS
# `deploy_brain.py` : il lance `gcloud builds submit` puis `gcloud run deploy`
# directement. C'est par la que l'image servie du 2026-08-24 est arrivee. Un
# garde branche uniquement dans le script serait donc du theatre.


def _runner(brain_url, web_llm_url):
    """Un `run(cmd) -> stdout` sans reseau, injecte dans le garde."""

    def run(cmd_args):
        if "--format=json" in " ".join(cmd_args):
            return _json.dumps(
                {
                    "spec": {
                        "template": {
                            "spec": {
                                "containers": [
                                    {
                                        "env": [
                                            {
                                                "name": "LLM_API_URL",
                                                "value": web_llm_url,
                                            }
                                        ]
                                    }
                                ]
                            }
                        }
                    }
                }
            )
        return brain_url

    return run


def test_the_guard_exits_non_zero_when_a_rebuild_would_kill_text():
    from scripts.deploy.gcp.verify_text_serving import main

    assert main(run=_runner(BRAIN, BRAIN)) != 0


def test_the_guard_exits_zero_when_text_is_served_elsewhere():
    from scripts.deploy.gcp.verify_text_serving import main

    assert main(run=_runner(BRAIN, LLM)) == 0


def test_the_ci_brain_job_runs_the_guard_before_building():
    """Sans cette assertion, le garde protege le script local et laisse passer
    le seul chemin qui deploie reellement le brain."""
    import pathlib

    import yaml

    root = pathlib.Path(__file__).resolve().parents[2]
    workflow = yaml.safe_load(
        (root / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    )

    # On lit les ETAPES, pas le texte brut : un simple commentaire mentionnant
    # « builds submit » suffirait a fausser une comparaison de positions -- ce
    # qui est arrive en ecrivant ce test.
    steps = workflow["jobs"]["deploy-brain-to-prod"]["steps"]
    commands = [step.get("run") or "" for step in steps]

    guard_at = next(
        (i for i, cmd in enumerate(commands) if "verify_text_serving" in cmd), None
    )
    build_at = next(
        (i for i, cmd in enumerate(commands) if "builds submit" in cmd), None
    )

    assert (
        guard_at is not None
    ), "le job brain de la CI n'appelle pas verify_text_serving"
    assert build_at is not None, "le job brain de la CI ne construit plus l'image ?"
    assert guard_at < build_at, (
        "le garde doit passer AVANT `gcloud builds submit` : sinon on paie la "
        "construction pour apprendre qu'elle casse la prod"
    )


# --- Les 9 jobs comptent autant que le web ---------------------------------
#
# Le mode de panne de ce depot, deja paye le 2026-09-06 : on met le SERVICE WEB
# a jour et on oublie les jobs, qui tournent sur `web:latest` avec leur propre
# configuration. Un garde qui ne lit que le web dirait « sain » alors que les 9
# jobs pointent encore leur texte sur le brain.


def _runner_with_jobs(brain_url, web_llm_url, job_llm_urls):
    """`run(cmd) -> stdout` couvrant services ET jobs."""

    def run(cmd_args):
        joined = " ".join(cmd_args)
        if "jobs list" in joined:
            return "\n".join(job_llm_urls)
        if "jobs describe" in joined:
            name = cmd_args[cmd_args.index("describe") + 1]
            return _json.dumps(
                {
                    "spec": {
                        "template": {
                            "spec": {
                                "template": {
                                    "spec": {
                                        "containers": [
                                            {
                                                "env": [
                                                    {
                                                        "name": "LLM_API_URL",
                                                        "value": job_llm_urls[name],
                                                    }
                                                ]
                                            }
                                        ]
                                    }
                                }
                            }
                        }
                    }
                }
            )
        if "--format=json" in joined:
            return _json.dumps(
                {
                    "spec": {
                        "template": {
                            "spec": {
                                "containers": [
                                    {
                                        "env": [
                                            {
                                                "name": "LLM_API_URL",
                                                "value": web_llm_url,
                                            }
                                        ]
                                    }
                                ]
                            }
                        }
                    }
                }
            )
        return brain_url

    return run


def _audit(runner):
    from scripts.deploy.gcp.verify_text_serving import audit_live

    return audit_live(
        runner,
        project_id="animetix",
        brain_name="animetix-brain",
        brain_region="europe-west1",
        web_name="animetix-web",
        web_region="europe-west9",
        jobs_region="europe-west9",
    )


def test_a_job_still_aimed_at_the_brain_is_flagged_even_when_the_web_is_clean():
    """Le web repointe, les jobs oublies : exactement la panne du 2026-09-06.
    Un garde aveugle aux jobs laisserait reconstruire et couperait leur texte."""
    breakages = _audit(
        _runner_with_jobs(
            BRAIN,
            web_llm_url=LLM,
            job_llm_urls={
                "animetix-sync-catalog": BRAIN,
                "animetix-manga-updates": LLM,
            },
        )
    )

    assert breakages == ["animetix-sync-catalog"]


def test_nothing_is_flagged_when_web_and_jobs_all_point_elsewhere():
    breakages = _audit(
        _runner_with_jobs(
            BRAIN,
            web_llm_url=LLM,
            job_llm_urls={"animetix-sync-catalog": LLM, "animetix-manga-updates": LLM},
        )
    )

    assert breakages == []
