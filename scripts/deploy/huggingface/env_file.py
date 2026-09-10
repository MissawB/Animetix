#!/usr/bin/env python3
"""Lecture du `.env` du dépôt, pour les lanceurs Hugging Face.

Extrait tel quel de `launch_hf_job.py`, qui portait la seule copie. Le jeton
d'écriture MissawB ne vit que là : chaque lanceur doit le lire, et deux
lectures écrites séparément finiraient par ne plus traiter les guillemets de
la même façon.

Stdlib uniquement, et pas de dépendance à `python-dotenv` : ces scripts sont
lancés en exécution directe depuis un checkout, avant tout environnement
d'entraînement.
"""

import os
import pathlib


def project_root() -> pathlib.Path:
    """La racine du dépôt, depuis `scripts/deploy/huggingface/`."""
    return pathlib.Path(__file__).resolve().parents[3]


def load_env_file(path=None) -> dict:
    """Les paires clé/valeur du `.env`, ou `{}` s'il n'existe pas.

    Volontairement tolérant, comme la version qu'il remplace : une ligne sans
    `=` est ignorée plutôt que fatale — un `.env` de poste de développement
    n'est pas un fichier de configuration validé.
    """
    path = pathlib.Path(project_root() / ".env" if path is None else path)
    values: dict = {}
    if not path.exists():
        return values
    with open(path, "r", encoding="utf-8") as handle:
        for line in handle:
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            key, sep, raw = stripped.partition("=")
            if not sep:
                continue
            values[key.strip()] = raw.strip().strip('"').strip("'")
    return values


def environ_with_env_file(path=None) -> dict:
    """`os.environ` enrichi du `.env` — l'environnement à passer au CLI `hf`.

    C'est ainsi que le jeton atteint `--secrets HF_TOKEN` : le CLI le lit dans
    son propre environnement (`_get_extended_environ`), il ne transite jamais
    par la ligne de commande.
    """
    merged = os.environ.copy()
    merged.update(load_env_file(path))
    return merged
