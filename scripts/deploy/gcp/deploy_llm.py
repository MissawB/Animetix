import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request

import yaml

# Windows consoles/redirected pipes default to cp1252, which cannot encode the
# ✅ (and other non-Latin-1) characters this script and gcloud emit. Without
# this, a fully successful deploy crashes on its final status print with
# UnicodeEncodeError and exits non-zero. Force UTF-8 so success reports as success.
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")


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


def load_config():
    root = find_project_root()
    config_path = os.path.join(root, "deploy", "deployments.yaml")
    with open(config_path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def get_git_tag():
    try:
        res = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True
        )
        if res.returncode == 0:
            return res.stdout.strip()
    except Exception:
        pass
    return "latest"


def _expected_tags():
    """Tags que le CODE demandera, lus à leur source unique.

    `local_models.py` est un module pur (il n'importe qu'`os`) : l'importer ici
    ne tire ni Django ni torch. Le lire plutôt que le recopier est le point
    entier de l'assertion -- un tag dupliqué dans un script de déploiement
    resterait vert après une dérive du code.
    """
    root = find_project_root()
    backend = os.path.join(root, "backend")
    if backend not in sys.path:
        sys.path.insert(0, backend)
    from core.utils.local_models import (  # noqa: E402
        GUARDRAIL_OLLAMA_MODEL,
        LLM_OLLAMA_MODEL,
    )

    return [LLM_OLLAMA_MODEL, GUARDRAIL_OLLAMA_MODEL]


def _probe_served_tags(url, attempts=60, delay=10):
    """Échoue le déploiement si /health ne registre pas les tags attendus.

    Le service démarre à froid (~19 GB de poids à charger en VRAM) : on
    réessaie jusqu'à ~10 min avant de conclure. Un `/health` injoignable est un
    échec, pas un doute -- promouvoir sans preuve est exactement ce que cette
    sonde existe pour empêcher.
    """
    expected = _expected_tags()
    print(f"Probing {url}/health (expecting tags: {', '.join(expected)})")
    body = None
    for i in range(1, attempts + 1):
        try:
            with urllib.request.urlopen(
                f"{url}/health", timeout=15
            ) as resp:  # nosec B310
                body = json.loads(resp.read().decode("utf-8"))
            break
        except Exception as exc:
            print(f"Attempt {i}/{attempts}: {exc} - retrying in {delay}s")
            time.sleep(delay)
    if body is None:
        print("ERROR: the LLM service never answered /health. Deployment is NOT sane.")
        sys.exit(1)

    registered = {
        entry.get("name") for entry in body.get("models", []) if isinstance(entry, dict)
    }
    if not registered:
        print(
            "ERROR: /health advertises no model list. Either the image does not set "
            "SERVES_TEXT=1 (it is not the LLM image), or Ollama is not running -- "
            f"body: {body}"
        )
        sys.exit(1)
    missing = [
        tag
        for tag in expected
        if tag not in registered and f"{tag}:latest" not in registered
    ]
    if missing:
        print(f"registered tags: {', '.join(sorted(registered))}")
        print(
            f"ERROR: the LLM service does not register {missing} - every call routed "
            "to it would 404 while /health keeps saying online."
        )
        sys.exit(1)
    if body.get("status") != "online":
        print(f"ERROR: the LLM service grades itself as {body.get('status')!r}.")
        sys.exit(1)
    print(f"OK: {sorted(registered)} registered, status online.")


def main():
    config = load_config()
    project_id = config["global"]["project_id"]
    llm_config = config["gcp_services"]["llm"]

    git_tag = get_git_tag()
    image_tag = f"{llm_config['image_base']}:{git_tag}"

    # Step 1 : build. `_BUILD_TARGET=llm` explicitement -- le défaut `all`
    # reconstruirait web + brain + dataflow pour rien.
    print("\n--- Step 1: Building LLM image with Google Cloud Build ---")
    run_command(
        [
            "gcloud",
            "builds",
            "submit",
            "--config=cloudbuild.yaml",
            f"--project={project_id}",
            f"--substitutions=_BUILD_TARGET=llm,_TAG={git_tag}",
            ".",
        ]
    )

    # Step 2 : déploiement. Tout le dimensionnement vient du manifeste : le
    # budget VRAM (~20.0 GiB sur 22.0) ne doit pas se décider à deux endroits.
    print("\n--- Step 2: Deploying LLM service with Nvidia L4 GPU ---")
    secrets_str = ",".join(llm_config["secrets"])
    env_vars_str = ",".join(f"{k}={v}" for k, v in llm_config["env_vars"].items())

    run_command(
        [
            "gcloud",
            "beta",
            "run",
            "deploy",
            llm_config["name"],
            f"--image={image_tag}",
            f"--region={llm_config['region']}",
            f"--service-account={llm_config['service_account']}",
            f"--network={llm_config['vpc_network']}",
            f"--subnet={llm_config['vpc_subnet']}",
            "--vpc-egress=private-ranges-only",
            f"--gpu={llm_config['gpu']}",
            f"--gpu-type={llm_config['gpu_type']}",
            f"--cpu={llm_config['cpu']}",
            f"--memory={llm_config['memory']}",
            "--no-cpu-throttling",
            f"--min-instances={llm_config['min_instances']}",
            f"--max-instances={llm_config['max_instances']}",
            f"--set-secrets={secrets_str}",
            f"--set-env-vars={env_vars_str}",
            f"--port={llm_config['port']}",
            "--allow-unauthenticated",
            f"--project={project_id}",
        ]
    )

    # Step 3 : l'URL, à poser dans LLM_API_URL côté web.
    print("\n--- Step 3: Retrieving LLM service URL ---")
    url = run_command(
        [
            "gcloud",
            "run",
            "services",
            "describe",
            llm_config["name"],
            f"--region={llm_config['region']}",
            "--format=value(status.url)",
            f"--project={project_id}",
        ]
    ).stdout.strip()
    # Garde reprise de deploy_brain.py : sans elle, l'étape de liaison ci-dessous
    # poserait une chaîne VIDE sur animetix-web, et `check_llm_config` ne le
    # dirait qu'au prochain démarrage du web, en ConfigurationError.
    if not url:
        print("Error: Could not retrieve the LLM service URL.")
        sys.exit(1)
    print(f"LLM API URL is: {url}")

    # Step 4 : la sonde post-déploiement. Elle vient du canari du brain, qui ne
    # peut plus la porter (le brain ne sert plus de texte et son /health n'a
    # plus de clé `models`). Elle vit ici parce que c'est ICI que le texte est
    # servi.
    #
    # Ce qu'elle ferme : la panne de juillet 2026. LLM_MODEL_NAME pointait un
    # tag que nulle image n'enregistrait, Ollama 404ait sur CHAQUE génération,
    # et une simple sonde de joignabilité rendait 200/online pendant six
    # semaines. Un code HTTP ne prouve rien ; la liste des tags registrés, si.
    #
    # Le tag attendu est LU dans local_models.py, jamais recopié : deux sources
    # de vérité pour un même tag, c'est une assertion qui reste verte après une
    # dérive.
    print("\n--- Step 4: Probing that the served tag is actually registered ---")
    _probe_served_tags(url)

    # Step 5 : liaison dans le service web Django principal. Un `print` n'est
    # pas un déploiement : sans ce `--update-env-vars`, LLM_API_URL n'est posée
    # sur AUCUN service, `os.getenv("LLM_API_URL", "")` rend une chaîne vide et
    # le Singleton d'inférence lève ConfigurationError à django.setup().
    print("\n--- Step 5: Linking LLM_API_URL to animetix-web ---")
    run_command(
        [
            "gcloud",
            "run",
            "services",
            "update",
            config["gcp_services"].get("web", {}).get("name", "animetix-web"),
            f"--region={config['global']['regions']['web']}",
            f"--update-env-vars=LLM_API_URL={url}",
            f"--project={project_id}",
        ]
    )

    print(f"\nLLM_API_URL={url}")
    print("\n✅ animetix-llm deployed, tag verified, and linked to Django!")


if __name__ == "__main__":
    main()
