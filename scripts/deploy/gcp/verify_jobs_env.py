"""Compare l'environnement LIVE des jobs Cloud Run a ce que la prod exige.

Pourquoi une garde en ligne, alors que `test_llm_credentials_are_provisioned.py`
verifie deja que `deploy_jobs.py` monte les bonnes cles : parce que ce test
etait VERT pendant toute la panne du 2026-09-06. Il lit un source. Le source
etait juste. Ce qui manquait, c'est que personne ne l'avait applique.

Le mecanisme, a retenir : `deploy-to-prod` ne fait qu'un
`gcloud run deploy animetix-web`, mais les 8 jobs tournent sur le tag
`web:latest`. Un deploiement web leur pousse donc le nouveau CODE sans que
leur CONFIGURATION soit rejouee -- `deploy_jobs.py` n'est appele par aucun
workflow. Le jour ou `settings.py` a rendu `LLM_API_KEY` obligatoire, les jobs
ont recu la nouvelle exigence sans la nouvelle variable, et sont morts a
`django.setup()` un par un dans la nuit, workflow vert.

Ce script lit `gcloud`, pas le manifeste : `deployments.yaml` decrit une
intention, pas l'etat reel.
"""

import argparse
import ast
import json
import pathlib
import shutil
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.deploy.gcp import deploy_jobs  # noqa: E402

SETTINGS = ROOT / "backend" / "api" / "animetix_project" / "settings.py"


class VacuousAuditError(RuntimeError):
    """L'audit ne peut rien conclure -- et le dire est le seul comportement sur.

    Une garde qui n'a rien observe, ou qui n'exige rien, rend « conforme » sur
    n'importe quelle prod. C'est precisement le mensonge qu'elle existe pour
    empecher : ce depot a deja paye deux fois un vert qui ne mesurait rien.
    """


def required_env_names():
    """Les noms que `deploy_jobs.py` pose reellement sur chaque job."""
    names = set(
        deploy_jobs.job_env_vars(
            "https://brain.invalid", "https://llm.invalid", "model.invalid"
        )
    )
    for mount in deploy_jobs.SECRET_MOUNTS.split(","):
        names.add(mount.split("=", 1)[0].strip())
    return names


def _env_var_read(node):
    """Le nom de variable d'environnement lu par `env(...)` / `env.bool(...)`."""
    if not isinstance(node, ast.Call):
        return None
    func = node.func
    reads_env = (isinstance(func, ast.Name) and func.id == "env") or (
        isinstance(func, ast.Attribute)
        and isinstance(func.value, ast.Name)
        and func.value.id == "env"
    )
    if not reads_env or not node.args:
        return None
    first = node.args[0]
    if isinstance(first, ast.Constant) and isinstance(first.value, str):
        return first.value
    return None


def _raises_improperly_configured(node):
    return any(
        isinstance(stmt, ast.Raise)
        and isinstance(stmt.exc, ast.Call)
        and isinstance(stmt.exc.func, ast.Name)
        and stmt.exc.func.id == "ImproperlyConfigured"
        for stmt in ast.walk(node)
    )


def production_required_settings(source=None):
    """Les variables dont l'absence fait lever `ImproperlyConfigured` en prod.

    Extraites de `settings.py` plutot que recopiees : une liste recopiee ne
    suivrait pas l'ajout d'une exigence, et c'est exactement cet ajout-la qui
    a tue les jobs. On relie chaque variable Python au litteral qu'elle lit
    (`SECRET_KEY = env("DJANGO_SECRET_KEY")`), puis on garde celles qui
    apparaissent dans la condition d'un raise, sous `if IS_PRODUCTION:`.
    """
    tree = ast.parse(SETTINGS.read_text(encoding="utf-8") if source is None else source)

    reads = {}
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Assign)
            and len(node.targets) == 1
            and isinstance(node.targets[0], ast.Name)
        ):
            var = _env_var_read(node.value)
            if var:
                reads[node.targets[0].id] = var

    required = set()
    for block in ast.walk(tree):
        if not (
            isinstance(block, ast.If)
            and isinstance(block.test, ast.Name)
            and block.test.id == "IS_PRODUCTION"
        ):
            continue
        for guard in ast.walk(block):
            if not isinstance(guard, ast.If) or not _raises_improperly_configured(
                guard
            ):
                continue
            for name in ast.walk(guard.test):
                if isinstance(name, ast.Name) and name.id in reads:
                    required.add(reads[name.id])
    return required


def audit_jobs(live_env_by_job, required):
    """Les noms manquants, par job. Un job conforme n'apparait pas.

    Sur-ensemble et non egalite : la prod porte des variables posees a la main
    que le manifeste ignore, et echouer dessus rendrait la garde inutilisable.
    """
    if not required:
        raise VacuousAuditError(
            "aucune variable exigee : la liste de deploy_jobs.py n'a pas ete lue, "
            "et l'audit declarerait conforme n'importe quelle prod"
        )
    if not live_env_by_job:
        raise VacuousAuditError(
            "aucun job observe : mauvais projet, mauvaise region ou droits "
            "manquants. Zero observation ne prouve pas zero probleme"
        )

    problems = {}
    for job_name, present in live_env_by_job.items():
        missing = sorted(required - set(present))
        if missing:
            problems[job_name] = missing
    return problems


def fatal_problems(problems, demanded):
    """Les manques qui empechent le job de DEMARRER, isoles du reste.

    `settings.py` leve `ImproperlyConfigured` a l'import sur ces variables-la :
    le job meurt avant Django, quoi qu'il fasse. Les autres manques sont des
    derives -- reelles, a corriger, mais le job demarre. Melanger les deux
    gravites dans un seul cri est la meilleure facon de le faire ignorer.
    """
    fatal = {}
    for job_name, missing in problems.items():
        blocking = sorted(set(missing) & set(demanded))
        if blocking:
            fatal[job_name] = blocking
    return fatal


def gcloud_command(args):
    """La commande gcloud, executable resolu.

    Sur Windows `gcloud` est un `.cmd` : lance sous son nom nu, `CreateProcess`
    leve `FileNotFoundError`. `deploy_jobs.run_command` resout depuis toujours.
    """
    return [shutil.which("gcloud") or "gcloud", *args]


def _run_gcloud(args):
    try:
        return subprocess.run(gcloud_command(args), text=True, capture_output=True)
    except OSError as exc:
        raise VacuousAuditError(
            f"gcloud est introuvable ou n'a pas pu etre lance ({exc}) : "
            "l'audit n'a rien observe, il ne conclut pas"
        ) from exc


def live_env_by_job(project, region):
    """L'etat REEL, lu par gcloud. Le manifeste n'est pas consulte ici."""
    listing = _run_gcloud(
        [
            "run",
            "jobs",
            "list",
            f"--project={project}",
            f"--region={region}",
            "--format=value(metadata.name)",
        ]
    )
    if listing.returncode != 0:
        raise VacuousAuditError(f"gcloud run jobs list a echoue : {listing.stderr}")

    found = {}
    for job_name in (line.strip() for line in listing.stdout.splitlines()):
        if not job_name:
            continue
        described = _run_gcloud(
            [
                "run",
                "jobs",
                "describe",
                job_name,
                f"--project={project}",
                f"--region={region}",
                "--format=json",
            ]
        )
        if described.returncode != 0:
            raise VacuousAuditError(
                f"gcloud run jobs describe {job_name} a echoue : {described.stderr}"
            )
        spec = json.loads(described.stdout)
        env = spec["spec"]["template"]["spec"]["template"]["spec"]["containers"][0].get(
            "env", []
        )
        found[job_name] = {entry["name"] for entry in env}
    return found


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", default="animetix")
    parser.add_argument("--region", default="europe-west9")
    args = parser.parse_args()

    required = required_env_names()
    demanded = production_required_settings()
    missing_from_deploy = demanded - required
    if missing_from_deploy:
        print(
            "ECHEC: settings.py exige en production des variables que "
            f"deploy_jobs.py ne monte pas : {sorted(missing_from_deploy)}"
        )
        return 1

    try:
        problems = audit_jobs(live_env_by_job(args.project, args.region), required)
    except VacuousAuditError as exc:
        print(f"ECHEC: audit impossible -- {exc}")
        return 1

    if problems:
        fatal = fatal_problems(problems, demanded)
        print("ECHEC: la configuration des jobs a derive de deploy_jobs.py.\n")
        if fatal:
            print(
                "MORTEL -- ces jobs tournent deja sur la nouvelle image et "
                "mourront a django.setup() a leur prochaine execution, comme "
                "le 2026-09-06 :"
            )
            for job_name, missing in sorted(fatal.items()):
                print(f"  {job_name} : manque {', '.join(missing)}")
            print()
        drift = {
            job_name: sorted(set(missing) - set(fatal.get(job_name, [])))
            for job_name, missing in problems.items()
        }
        drift = {job_name: m for job_name, m in drift.items() if m}
        if drift:
            print(
                "DERIVE -- le job demarre, mais il lui manque des variables que "
                "deploy_jobs.py monte ; il echouera s'il les utilise :"
            )
            for job_name, missing in sorted(drift.items()):
                print(f"  {job_name} : manque {', '.join(missing)}")
        print(
            "\nReparer en cible, PAS avec deploy_jobs.py en bloc (il "
            "reappliquerait aussi les schedulers, dont ceux mis en pause "
            "volontairement) :\n"
            "  gcloud run jobs update <job> --region=<region> \\\n"
            "    --update-secrets=<NOM>=<NOM>:latest --update-env-vars=<NOM>=<valeur>"
        )
        return 1

    print(f"OK: les {len(required)} variables attendues sont montees sur chaque job.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
