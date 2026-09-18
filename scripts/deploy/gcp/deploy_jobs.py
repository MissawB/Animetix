import argparse
import json
import os
import shutil
import subprocess
import sys

import yaml

# Les secrets montes sur CHAQUE job. Constante de module, et non litteral
# enfoui dans `main()`, pour que `verify_jobs_env.py` audite la prod contre la
# liste reellement appliquee -- une copie derive, et une garde qui derive de ce
# qu'elle garde ne garde rien.
SECRET_MOUNTS = (
    "DJANGO_SECRET_KEY=DJANGO_SECRET_KEY:latest,"
    "BRAIN_API_KEY=BRAIN_API_KEY:latest,"
    # DJANGO_ENV=production ci-dessus => settings.py leve
    # ImproperlyConfigured si LLM_API_KEY vaut encore la cle de dev.
    # Sans ce montage, les 8 jobs meurent a django.setup().
    "LLM_API_KEY=LLM_API_KEY:latest,"
    "TMDB_API_KEY=TMDB_API_KEY:latest,"
    "DATABASE_URL=DATABASE_URL:latest,"
    "REDIS_URL=REDIS_URL:latest,"
    "IGDB_CLIENT_ID=IGDB_CLIENT_ID:latest,"
    "HF_TOKEN=HF_TOKEN:latest,"
    "HF_SPACES=HF_SPACES:latest,"
    "IGDB_CLIENT_SECRET=IGDB_CLIENT_SECRET:latest,"
    "WANDB_API_KEY=WANDB_API_KEY:latest,"
    "NEO4J_URI=NEO4J_URI:latest,"
    "NEO4J_USER=NEO4J_USER:latest,"
    "NEO4J_PASSWORD=NEO4J_PASSWORD:latest"
)


def job_env_vars(brain_api_url, llm_api_url, guardrail_model):
    """Les variables d'environnement claires posees sur chaque job.

    Fonction, et non dict de module, parce que trois valeurs se resolvent au
    moment du deploiement -- sur le service web, pour que les jobs ne puissent
    pas diverger de lui. Ses CLES, elles, sont le contrat que
    `verify_jobs_env.py` verifie sur la prod.

    `guardrail_model` : sans lui, les jobs moderaient avec le defaut du code
    (`qwen2.5:1.5b-instruct`, qui repond `unsafe` a tout -- mesure du
    2026-08-01) pendant que le web modere avec le 7B. Le 2026-09-07 le 1,5B a
    juge « haineuse » une question sur l'intrigue de Death Note. Mesure le
    meme jour, une fois le 7B pose : il la bloque AUSSI, deux fois sur deux,
    mais en SPOILER et avec une raison qui se tient -- ce n'est plus le
    modele qui deraille, c'est le gold set qui heurte la politique
    anti-spoiler. Cette variable aligne les jobs sur le web ; elle ne
    tranche pas ce conflit-la.
    """
    return {
        "ALLOWED_HOSTS": "*.run.app,missawb-animetix-web.hf.space,localhost,127.0.0.1",
        "DJANGO_ENV": "production",
        "BRAIN_API_URL": brain_api_url,
        "LLM_API_URL": llm_api_url,
        "GUARDRAIL_MODEL_NAME": guardrail_model,
        "DJANGO_DB_USE_IAM": "false",
        "SENTRY_DSN": "https://16adfd8a3ea5046c55ba1c7a4a919619@o4511298977202176.ingest.de.sentry.io/4511298998894672",
        # Bucket media prive (avatars, cases Sketchix, echantillons audio),
        # cree le 2026-09-18. settings.py REFUSE de demarrer en production
        # sans lui : avant, le backend GCS tournait sur bucket_name=None et
        # la premiere ecriture d'image aurait echoue.
        "GS_BUCKET_NAME": "animetix-media",
    }


def run_command(cmd_args, check=True):
    resolved_cmd = shutil.which(cmd_args[0])
    if resolved_cmd:
        cmd_args[0] = resolved_cmd

    print(f"Running: {' '.join(cmd_args)}")
    result = subprocess.run(cmd_args, text=True, capture_output=True)
    if result.returncode != 0:
        print(f"Error executing command: {' '.join(cmd_args)}")
        print(f"Stdout:\n{result.stdout}")
        print(f"Stderr:\n{result.stderr}")
        if check:
            sys.exit(result.returncode)
    else:
        if result.stdout:
            print(result.stdout)
        if result.stderr:
            print(result.stderr)
    return result


def find_project_root():
    current = os.path.abspath(__file__)
    for _ in range(4):
        current = os.path.dirname(current)
    return current


def job_retry_args(job):
    """Plafond de relances declare pour ce job, s'il en declare un.

    Cloud Run relance 3 fois par defaut. Sur un job qui echoue tard, ca refait
    tout le travail deja abouti — pour animetix-maintenance-mlops, tue chaque
    nuit par l'OOM killer, ca regenerait la carte du monde 4 fois, soit autant
    de fois un appel LLM par communaute. Un job qui ne declare rien garde le
    defaut : ce reglage ne doit pas bouger silencieusement pour tout le monde.
    """
    if "max_retries" not in job:
        return []
    return [f"--max-retries={job['max_retries']}"]


def delete_stale_scheduler_trigger(job_name, scheduler_region, project_id):
    """Retire le declencheur d'un job declare sans planification.

    Sans ca, passer un job a `schedule: ""` ne l'arretait pas : on sautait
    Cloud Scheduler, donc le `<job>-trigger` deja cree continuait de tourner
    pendant que le manifeste annoncait "a la demande". Le manifeste est la
    source de verite, y compris pour retirer une planification.
    """
    trigger_name = f"{job_name}-trigger"
    existing = run_command(
        [
            "gcloud",
            "scheduler",
            "jobs",
            "describe",
            trigger_name,
            f"--location={scheduler_region}",
            f"--project={project_id}",
        ],
        check=False,
    )
    if existing.returncode != 0:
        print(f"Job '{job_name}' has no schedule and no trigger — nothing to remove.")
        return

    print(f"Job '{job_name}' has no schedule — removing trigger '{trigger_name}'.")
    run_command(
        [
            "gcloud",
            "scheduler",
            "jobs",
            "delete",
            trigger_name,
            f"--location={scheduler_region}",
            f"--project={project_id}",
            "--quiet",
        ],
        check=False,
    )


def load_config():
    root = find_project_root()
    config_path = os.path.join(root, "deploy", "deployments.yaml")
    with open(config_path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def select_jobs(items, only=None):
    """Les jobs a deployer : tous, ou UN seul par son nom.

    Toute la journee du 2026-09-07 a tenu a une regle : ne jamais relancer ce
    script en bloc. La prod a derive du manifeste (trois schedulers en pause
    volontairement), et le script reapplique tout -- il reveillerait ces
    triggers et leurs reveils de L4. Mais CREER un job nouveau demande ses
    22 variables, ses 15 secrets, son reseau : ce que ce script sait faire.
    `--only` est la meme logique, restreinte a un nom. Un nom inconnu sort en
    erreur : zero job deploye « avec succes », c'est une faute de frappe qui
    passe pour un deploiement.
    """
    if only is None:
        return list(items)
    selected = [job for job in items if job["name"] == only]
    if not selected:
        known = ", ".join(job["name"] for job in items)
        print(
            f"ERROR: --only {only!r} ne correspond a aucun job du manifeste. Connus : {known}"
        )
        sys.exit(1)
    return selected


def main(argv=None):
    """`argv` explicite : sous pytest, `parse_args()` lirait les arguments de
    pytest et sortirait en erreur. Le point d'entree du script passe
    `sys.argv[1:]` ; un appel direct n'analyse rien."""
    parser = argparse.ArgumentParser(
        description="Deploie les jobs Cloud Run du manifeste."
    )
    parser.add_argument(
        "--only",
        default=None,
        help="Ne deployer que ce job (nom du manifeste). Sans lui : TOUS, schedulers compris.",
    )
    cli = parser.parse_args([] if argv is None else argv)

    config = load_config()
    project_id = config["global"]["project_id"]
    jobs_root = config["gcp_services"]["jobs"]

    region = jobs_root["region"]
    scheduler_region = jobs_root["scheduler_region"]
    service_account = jobs_root["service_account"]
    image = f"{jobs_root['image_base']}:latest"
    vpc_network = os.getenv("GCP_VPC_NETWORK", jobs_root["vpc_network"])
    vpc_subnet = os.getenv("GCP_VPC_SUBNET", jobs_root["vpc_subnet"])
    jobs_config = select_jobs(jobs_root["items"], only=cli.only)

    # 1. Enable Cloud Scheduler API
    print("Step 1: Enabling Cloud Scheduler API...")
    run_command(
        [
            "gcloud",
            "services",
            "enable",
            "cloudscheduler.googleapis.com",
            f"--project={project_id}",
        ]
    )

    # DEUX URL, pas une (revue finale, 2026-08-26). LLM_API_URL est celle que
    # validate_inference_config exige et que le Singleton d'inference construit
    # a django.setup() ; BRAIN_API_URL reste indispensable a la vision
    # (`vision_api_url`) et aux pipelines de synchro. Une seule manquante et les
    # 8 jobs meurent a l'import, en pleine nuit, dans des logs que personne ne
    # lit.
    web_service = config["gcp_services"].get("web", {}).get("name", "animetix-web")

    def _resolve_url(var_name, hint):
        value = os.getenv(var_name, "").strip()
        if not value:
            res = run_command(
                [
                    "gcloud",
                    "run",
                    "services",
                    "describe",
                    web_service,
                    f"--region={config['global']['regions']['web']}",
                    f"--project={project_id}",
                    "--format=json",
                ],
                check=False,
            )
            try:
                svc = json.loads(res.stdout or "{}")
                envs = svc["spec"]["template"]["spec"]["containers"][0].get("env", [])
                value = next(
                    (e.get("value", "") for e in envs if e.get("name") == var_name),
                    "",
                ).strip()
            except (json.JSONDecodeError, KeyError, IndexError, TypeError):
                value = ""
        if not value:
            print(
                f"ERROR: could not resolve {var_name} (not in env and not found on "
                f"the {web_service} service). {hint}\n"
                f"Set {var_name}=... before running this script."
            )
            sys.exit(1)
        return value

    brain_api_url = _resolve_url(
        "BRAIN_API_URL",
        "Deploy the web service + deploy_brain.py first. "
        "The jobs would crash on django.setup() without it.",
    )
    llm_api_url = _resolve_url(
        "LLM_API_URL",
        "Deploy the web service + deploy_llm.py first. "
        "The jobs would crash on django.setup() without it.",
    )
    # Pas une URL, mais la meme regle : le web est la reference, les jobs le
    # suivent. Sans cette valeur les jobs demarrent -- et moderent avec le
    # 1,5B par defaut du code, qui bloque des questions anodines.
    guardrail_model = _resolve_url(
        "GUARDRAIL_MODEL_NAME",
        "ci.yml declares it on the web deploy; the jobs must moderate with the "
        "same model as the web.",
    )

    # Write env vars to a YAML file to avoid Windows shell escaping/comma issues
    env_vars_data = job_env_vars(brain_api_url, llm_api_url, guardrail_model)

    temp_yaml_path = "env_vars_temp.yaml"
    with open(temp_yaml_path, "w", encoding="utf-8") as f:
        yaml.dump(env_vars_data, f, default_flow_style=False)

    try:
        secrets = SECRET_MOUNTS

        for job in jobs_config:
            job_name = job["name"]

            # 2. Check and Create/Update Cloud Run Job
            print(f"\nChecking Cloud Run Job status for '{job_name}'...")
            check_job = run_command(
                [
                    "gcloud",
                    "run",
                    "jobs",
                    "describe",
                    job_name,
                    f"--region={region}",
                    f"--project={project_id}",
                ],
                check=False,
            )

            action = "update" if check_job.returncode == 0 else "create"
            print(
                f"Job '{job_name}' check returned code {check_job.returncode}. Action: {action}"
            )

            deploy_cmd = [
                "gcloud",
                "run",
                "jobs",
                action,
                job_name,
                f"--image={image}",
                "--command=python",
                f"--args={job['args']}",
                f"--region={region}",
                f"--service-account={service_account}",
                f"--network={vpc_network}",
                f"--subnet={vpc_subnet}",
                "--vpc-egress=private-ranges-only",
                # Direct VPC and a connector are mutually exclusive; updating a
                # job that still carries the legacy connector needs the clear.
                *(["--clear-vpc-connector"] if action == "update" else []),
                f"--memory={job['memory']}",
                f"--cpu={job['cpu']}",
                f"--task-timeout={job.get('timeout', '3600s')}",
                *job_retry_args(job),
                f"--env-vars-file={temp_yaml_path}",
                f"--set-secrets={secrets}",
                f"--project={project_id}",
            ]

            run_command(deploy_cmd)

            if not job.get("schedule"):
                delete_stale_scheduler_trigger(job_name, scheduler_region, project_id)
                continue

            # 3. Check and Create/Update Cloud Scheduler Job
            scheduler_job_name = f"{job_name}-trigger"
            print(f"Checking Cloud Scheduler Job status for '{scheduler_job_name}'...")
            check_sched = run_command(
                [
                    "gcloud",
                    "scheduler",
                    "jobs",
                    "describe",
                    scheduler_job_name,
                    f"--location={scheduler_region}",
                    f"--project={project_id}",
                ],
                check=False,
            )

            sched_action = "update" if check_sched.returncode == 0 else "create"
            uri = f"https://{region}-run.googleapis.com/v2/projects/{project_id}/locations/{region}/jobs/{job_name}:run"

            sched_cmd = [
                "gcloud",
                "scheduler",
                "jobs",
                sched_action,
                "http",
                scheduler_job_name,
                f"--location={scheduler_region}",
                f"--schedule={job['schedule']}",
                "--time-zone=Europe/Paris",
                f"--uri={uri}",
                "--http-method=POST",
                f"--oauth-service-account-email={service_account}",
                f"--project={project_id}",
            ]

            run_command(sched_cmd)

        print(f"\nAll {len(jobs_config)} jobs deployed successfully!")

    finally:
        if os.path.exists(temp_yaml_path):
            os.remove(temp_yaml_path)


if __name__ == "__main__":
    main(sys.argv[1:])
