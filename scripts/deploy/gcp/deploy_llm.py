import os
import shutil
import subprocess
import sys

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
    print(f"\nLLM_API_URL={url}")


if __name__ == "__main__":
    main()
