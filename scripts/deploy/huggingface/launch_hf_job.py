#!/usr/bin/env python3
"""Lanceur de l'ANCIENNE recette Qwen3.5 sur Hugging Face Jobs.

Conservé tel quel pour cette recette-là. L'entraînement Otaku sur Qwen3.8-27B
se lance par `launch_otaku_training.py`, qui téléverse en plus les modules
frères dont `train_otaku_qwen38.py` a besoin et vérifie, dans le job, que le
code exécuté est bien celui du checkout.

Deux corrections par rapport à la version d'origine, aucune sur le
comportement voulu :

- la lecture du `.env` vient de `env_file.py`, partagée avec l'autre lanceur ;
- le script visé était `scripts/deploy/hf_train_qwen35.py`, qui n'existe pas
  (le fichier vit sous `scripts/deploy/huggingface/`). MESURÉ dans
  huggingface_hub 0.36.2 : `if is_url or not Path(script).is_file()` — un
  chemin inexistant n'est pas une erreur, il est envoyé au job comme une
  COMMANDE. Le job partait, était facturé, et échouait dans le conteneur. Le
  chemin est corrigé et son existence vérifiée ici, avant de payer.
"""

import os
import pathlib
import subprocess
import sys

try:  # pragma: no cover - dépend du mode de lancement
    from scripts.deploy.huggingface.env_file import (
        environ_with_env_file,
        load_env_file,
        project_root,
    )
except ImportError:  # pragma: no cover - exécution directe
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
    from env_file import environ_with_env_file, load_env_file, project_root

SCRIPT = pathlib.Path(__file__).resolve().parent / "hf_train_qwen35.py"


def main(argv=None, *, runner=subprocess.run) -> int:
    custom_env = environ_with_env_file()

    token = custom_env.get("HF_TOKEN")
    if not token:
        print("Error: HF_TOKEN not found in .env file.")
        return 1

    if not SCRIPT.is_file():
        print(
            f"Error: {SCRIPT} est introuvable. `hf jobs uv run` traiterait ce "
            "chemin comme une commande et le job échouerait dans le conteneur, "
            "après facturation."
        )
        return 1

    root = project_root()
    hf_path = os.path.join(str(root), ".venv", "Scripts", "hf")
    if not os.path.exists(hf_path) and not os.path.exists(hf_path + ".exe"):
        hf_path = "hf"

    cmd = [
        hf_path,
        "jobs",
        "uv",
        "run",
        "--flavor",
        "a10g-large",
        "--timeout",
        "2h",
        "--secrets",
        "HF_TOKEN",
        "-d",
        str(SCRIPT),
    ]

    print(f"Executing: {' '.join(cmd)}")
    result = runner(cmd, env=custom_env, capture_output=True, text=True)

    if result.returncode == 0:
        print("HF Job successfully submitted!")
        print(result.stdout)
        return 0

    print("Failed to submit HF Job.")
    print("Stdout:", result.stdout)
    print("Stderr:", result.stderr)
    return result.returncode


__all__ = ["load_env_file", "main", "SCRIPT"]


if __name__ == "__main__":
    raise SystemExit(main())
