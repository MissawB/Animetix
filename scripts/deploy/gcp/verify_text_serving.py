"""Refuse de reconstruire le brain tant que rien d'autre ne sert le texte.

Le piege, mesure le 2026-09-07 : l'image brain SERVIE date du 2026-08-24, soit
deux jours AVANT l'extraction du service de texte. Elle embarque donc encore
Ollama et repond 200 a `/generate`. Le CODE actuel, lui, refuse `/generate` et
`/moderate` sur cette image via `SERVES_TEXT` (`brain_service.py`, pose
uniquement par `Dockerfile.llm`). Or le service `animetix-llm` n'existe pas, et
`LLM_API_URL` designe le brain sur le web comme sur les 9 jobs.

Reconstruire ou redeployer le brain aujourd'hui coupe donc toute generation de
texte et toute moderation en production. Rien ne le signale : le deploiement
serait vert, et `/health` repondrait -- il ne depend pas du texte.

Pourquoi ce garde en ligne alors que `test_brain_image_serves_a_model.py`
existe : ce test lit des FICHIERS, et les fichiers sont corrects. Le fait qui
manque est un fait de production -- ou pointe reellement `LLM_API_URL`.
`deployments.yaml` ne peut pas y repondre non plus : il declare un service
`llm` qui n'a jamais ete deploye.
"""

import json
import pathlib
import shutil
import subprocess
import sys

import yaml


class VacuousAuditError(RuntimeError):
    """L'audit ne peut rien conclure -- et le dire est le seul comportement sur.

    Un garde qui n'a rien observe rend « conforme » sur n'importe quelle prod.
    C'est precisement le mensonge qu'il existe pour empecher.
    """


def _canonical(url):
    """Deux URL qui designent le meme service doivent se comparer egales.

    Cloud Run rend l'URL sans barre finale, mais rien n'empeche une
    configuration d'en poser une : comparer les chaines telles quelles ferait
    passer le garde au vert sur exactement le cas qu'il doit attraper.
    """
    return url.strip().rstrip("/").casefold()


def _llm_api_url_in(containers):
    """L'URL de generation de texte declaree par le premier conteneur qui en a une.

    `.get("value")` est deliberement sec : une variable montee depuis Secret
    Manager n'a pas de `value` mais un `valueFrom.secretKeyRef.name`. Se
    rabattre dessus rendrait « LLM_API_URL » comme si c'etait une URL -- une
    chaine jamais egale au brain, donc un garde vert qui croit avoir mesure.
    """
    for container in containers or ():
        for entry in container.get("env") or ():
            if entry.get("name") == "LLM_API_URL":
                return entry.get("value")
    return None


def _dig(payload, *path):
    node = payload
    for key in path:
        node = (node or {}).get(key)
    return node


def llm_api_url_of_service(payload):
    """Forme d'un service Cloud Run : `spec.template.spec.containers`."""
    return _llm_api_url_in(_dig(payload, "spec", "template", "spec", "containers"))


def llm_api_url_of_job(payload):
    """Forme d'un job Cloud Run : un `template.spec` de PLUS que le service.

    Lire a la profondeur du service rend `None` sans lever, donc sans rien
    signaler -- le garde ne verrait aucune charge.
    """
    return _llm_api_url_in(
        _dig(payload, "spec", "template", "spec", "template", "spec", "containers")
    )


def find_text_serving_breakages(*, brain_url, workload_llm_urls):
    """Les charges dont la generation de texte casserait au rebuild du brain.

    Renvoie leurs noms, tries par l'appelant. Une liste vide signifie que le
    texte est servi par un service distinct, donc qu'un rebuild du brain ne
    touche pas au texte.
    """
    if not _canonical(brain_url):
        raise VacuousAuditError(
            "Aucune URL de brain fournie : toute comparaison serait vide et le "
            "garde passerait au vert sans rien mesurer."
        )
    if not workload_llm_urls:
        raise VacuousAuditError(
            "Aucune charge observee : le garde ne peut rien conclure. Verifier "
            "que `gcloud` a bien rendu le service web et les jobs."
        )

    brain = _canonical(brain_url)
    return [name for name, url in workload_llm_urls.items() if _canonical(url) == brain]


# --- Lecture de la prod et point d'entree -----------------------------------
#
# Expose en ligne de commande parce qu'un chemin qui lance `gcloud` sans
# passer par `deploy_brain.py` doit pouvoir l'appeler : c'etait le job CI
# `deploy-brain-to-prod`, que ce garde arretait a chaque fois (l'image qu'il
# construisait n'a pas SERVES_TEXT) et qui a ete retire le 2026-10-02.

ROOT = pathlib.Path(__file__).resolve().parents[3]


def gcloud(cmd_args):
    """Execute `gcloud` et rend sa sortie standard, ou leve si l'appel echoue."""
    resolved = shutil.which(cmd_args[0])
    if resolved:
        cmd_args = [resolved, *cmd_args[1:]]
    result = subprocess.run(cmd_args, text=True, capture_output=True)
    if result.returncode != 0:
        raise RuntimeError(
            f"`{' '.join(cmd_args)}` a echoue ({result.returncode}) : {result.stderr}"
        )
    return result.stdout


def audit_live(
    run, *, project_id, brain_name, brain_region, web_name, web_region, jobs_region
):
    """Les charges dont le texte casserait si l'on reconstruisait le brain.

    Les JOBS comptent autant que le service web, et c'est le mode de panne
    propre a ce depot : un deploiement web ne rejoue pas leur configuration,
    donc repointer `LLM_API_URL` sur le web laisse les 9 jobs viser le brain.
    Le 2026-09-06, la meme dissymetrie les a tous tues a `django.setup()`.
    """
    brain_url = run(
        [
            "gcloud",
            "run",
            "services",
            "describe",
            brain_name,
            f"--region={brain_region}",
            f"--project={project_id}",
            "--format=value(status.url)",
        ]
    ).strip()

    web_payload = run(
        [
            "gcloud",
            "run",
            "services",
            "describe",
            web_name,
            f"--region={web_region}",
            f"--project={project_id}",
            "--format=json",
        ]
    )
    observed = {web_name: llm_api_url_of_service(json.loads(web_payload))}

    listing = run(
        [
            "gcloud",
            "run",
            "jobs",
            "list",
            f"--region={jobs_region}",
            f"--project={project_id}",
            "--format=value(metadata.name)",
        ]
    )
    # `.split()` et non `.splitlines()` : sous Windows gcloud rend des CRLF, et
    # un `\r` colle au nom transforme le `describe` suivant en erreur obscure.
    for job_name in listing.split():
        job_payload = run(
            [
                "gcloud",
                "run",
                "jobs",
                "describe",
                job_name,
                f"--region={jobs_region}",
                f"--project={project_id}",
                "--format=json",
            ]
        )
        observed[job_name] = llm_api_url_of_job(json.loads(job_payload))

    # Une charge sans `LLM_API_URL` ne genere pas de texte : elle n'est pas une
    # infraction, elle n'est simplement pas concernee.
    observed = {name: url for name, url in observed.items() if url}
    return find_text_serving_breakages(brain_url=brain_url, workload_llm_urls=observed)


def main(argv=None, run=None):
    """Rend 0 si reconstruire le brain est sur, 1 sinon."""
    del argv
    run = run or gcloud
    config = yaml.safe_load(
        (ROOT / "deploy" / "deployments.yaml").read_text(encoding="utf-8")
    )
    services = config["gcp_services"]
    brain = services["brain"]

    try:
        breakages = audit_live(
            run,
            project_id=config["global"]["project_id"],
            brain_name=brain["name"],
            brain_region=brain["region"],
            web_name=services.get("web", {}).get("name", "animetix-web"),
            web_region=config["global"]["regions"]["web"],
            # Les 9 jobs vivent dans la region du web (verifie par
            # `gcloud run jobs list --region=europe-west9` le 2026-09-07), pas
            # dans celle du brain.
            jobs_region=config["global"]["regions"]["web"],
        )
    except VacuousAuditError as unmeasured:
        print(f"[ARRET] Le controle n'a rien pu mesurer : {unmeasured}")
        return 1

    if breakages:
        print(
            "[ARRET] Reconstruire le brain couperait la generation de texte.\n"
            f"  Ces charges adressent leur texte au brain : {', '.join(sorted(breakages))}\n"
            "  Or l'image brain ne pose pas SERVES_TEXT, donc /generate et /moderate\n"
            "  y repondront 503 des le deploiement, sans que rien ne l'annonce.\n"
            "  Deployer d'abord un service qui sert le texte (animetix-llm), puis\n"
            "  faire pointer LLM_API_URL dessus."
        )
        return 1

    print("[OK] Le texte est servi ailleurs que par le brain : rebuild sans danger.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
