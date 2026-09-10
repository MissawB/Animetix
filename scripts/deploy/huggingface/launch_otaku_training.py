#!/usr/bin/env python3
"""Lance l'entraînement Otaku sur Hugging Face Jobs, sans laisser dériver le code.

    python scripts/deploy/huggingface/launch_otaku_training.py --smoke --dry-run
    python scripts/deploy/huggingface/launch_otaku_training.py --smoke
    python scripts/deploy/huggingface/launch_otaku_training.py

CE QUE CE SCRIPT FAIT, DANS L'ORDRE.

1. Il refuse si `scripts/training/` ou le point d'entrée diffèrent de HEAD.
   Sans ça, le SHA que le job affiche désigne un commit dont le code n'est pas
   celui qui tourne : l'empreinte resterait exacte et la provenance
   deviendrait un mensonge. `--allow-dirty` lève le refus, et marque alors le
   SHA d'un suffixe `-sale` pour que le journal du job continue de dire vrai.
2. Il téléverse `scripts/training/*.py` dans un dépôt de code (dataset privé),
   avec `delete_patterns` : ce qui a disparu en local disparaît là-bas.
3. Il mesure l'empreinte sha256 de ces fichiers — **la même fonction** que
   celle qui la recalculera dans le job, importée depuis `hf_job_entrypoint`,
   jamais recopiée.
4. Il appelle `hf jobs uv run` sur `hf_job_entrypoint.py`, en lui passant le
   dépôt, **l'oid du commit que le téléversement vient de créer**, l'empreinte
   et le SHA git.

POURQUOI L'OID ET PAS `main`.
`snapshot_download` sans `revision` prend `main` : deux lancements rapprochés
se voleraient leur code, et un job de 25 h relirait celui du suivant. On
épingle exactement comme huggingface_hub s'épingle lui-même pour le script
d'entrée (`.../resolve/{commit_hash}/{filename}`).

POURQUOI L'EMPREINTE EN PLUS DE L'OID.
L'oid dit *quelle* révision ; l'empreinte dit *quel contenu*, et elle est
recalculée dans le job sur les octets réellement reçus. Elle ne croit rien de
ce que le dépôt raconte sur lui-même. Voir le docstring de
`hf_job_entrypoint.py`.

CE QUI NE TRANSITE PAS PAR LA LIGNE DE COMMANDE.
Le jeton. `--secrets HF_TOKEN` est passé **sans valeur** : le CLI la lit dans
son propre environnement (`huggingface_hub.cli.jobs._get_extended_environ`),
que ce script enrichit du `.env`. Rien dans `argv`, donc rien dans les logs,
l'historique du shell ou un `ps`.

Et rien d'autre du `.env` : les variables envoyées au job sont une LISTE
BLANCHE (`JOB_ENV_KEYS`). En particulier `BASE_MODEL`, s'il traîne dans le
`.env`, ne part pas — `train_otaku_qwen38.py` sort en `SystemExit` dès qu'il
le voit, et le run mourrait au démarrage.
"""

import argparse
import os
import pathlib
import subprocess
import sys

# Import du point d'entrée : d'abord en paquet (c'est ainsi que les tests et
# un `python -m` le voient), sinon en frère (exécution directe, où sys.path[0]
# est ce répertoire). Les deux chemins doivent mener au MÊME objet module,
# sans quoi `code_digest` existerait en deux exemplaires — et une empreinte
# mesurée avec deux règles différentes ne garde rien.
try:  # pragma: no cover - dépend du mode de lancement
    from scripts.deploy.huggingface import (
        env_file as _env_file,
        hf_job_entrypoint as _entrypoint,
    )
except ImportError:  # pragma: no cover - exécution directe
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
    import env_file as _env_file
    import hf_job_entrypoint as _entrypoint

code_digest = _entrypoint.code_digest
load_env_file = _env_file.load_env_file

REPO_ROOT = _env_file.project_root()
TRAINING_DIR = REPO_ROOT / "scripts" / "training"
ENTRYPOINT = pathlib.Path(_entrypoint.__file__).resolve()

# Dépôt de code : un dataset PRIVÉ, distinct des deux dépôts de modèles
# (canonique et quarantaine). Ce n'est pas un artefact, c'est un véhicule.
DEFAULT_CODE_REPO = "MissawB/otaku-training-code"

# a100-large : le point de départ est un checkpoint 27B en 4-bit (22,4 Go) et
# la recette évalue en cours de route.
#
# LE PLANCHER VRAM EST MESURÉ, PLUS DEVINÉ (run de fumée du 2026-09-02) :
#   a10g-large (24 Go) -> bitsandbytes REFUSE, « Some modules are dispatched
#                         on the CPU or the disk »
#   l40sx1     (48 Go) -> le modèle SE CHARGE
# Le plancher de cette pile à max_length=4096 est donc entre les deux. Le
# « QLoRA works with 24GB » d'Unsloth ne vaut pas pour TRL + PEFT +
# bitsandbytes ici : descendre sous 48 Go, c'est payer le pull des 22,4 Go
# de poids pour mourir juste après.
DEFAULT_FLAVOR = "a100-large"
# La recette vise 15 à 40 h. Le dépassement de `--timeout` tue le job ; les
# checkpoints en quarantaine sont là pour que ça ne coûte pas tout.
DEFAULT_TIMEOUT = "40h"
# La fumée fait 5 pas et une évaluation. Elle paie quand même le chargement du
# modèle : ~1 h suffit largement, et borne la facture d'une répétition.
SMOKE_TIMEOUT = "2h"
# La répétition de checkpoint fait DEUX pas et deux poussées. Elle paie quand
# même le chargement du modèle (22,4 Go de poids), donc ~1 h suffit largement.
REHEARSAL_TIMEOUT = "2h"

# LISTE BLANCHE des variables envoyées au job. Tout le reste du `.env` reste
# sur ce poste.
JOB_ENV_KEYS = (
    "OTAKU_CODE_REPO",
    "OTAKU_CODE_REVISION",
    "OTAKU_CODE_DIGEST",
    "OTAKU_CODE_GIT_SHA",
    "OTAKU_WORKDIR",
    "SMOKE",
    "REHEARSE_CHECKPOINT",
)


def _git(*args) -> str:
    result = subprocess.run(
        ["git", *args],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        check=True,
    )
    return result.stdout


def head_sha(git_runner=_git) -> str:
    return git_runner("rev-parse", "HEAD").strip()


def dirty_training_sources(git_runner=_git, extra_paths=()) -> list:
    """Les fichiers qui voyagent et qui diffèrent de HEAD.

    Volontairement restreint aux chemins qui partent dans le job : un
    `git status` global rendrait le garde inutilisable dans ce dépôt (il y a
    toujours du bruit ailleurs), et un garde qu'on ne peut pas satisfaire est
    un garde qu'on supprime.
    """
    output = git_runner(
        "status",
        "--porcelain",
        "--",
        "scripts/training",
        "scripts/deploy/huggingface/hf_job_entrypoint.py",
        # `extra_paths` sert au lanceur de la BARRIERE : `hf jobs uv run`
        # televerse le point d'entree depuis le DISQUE, donc un point d'entree
        # modifie partirait sans que le SHA annonce le dise. Cette liste etait
        # figee sur le seul point d'entree d'entrainement ; le second serait
        # passe a travers.
        *extra_paths,
    )
    return [line[3:].strip() for line in output.splitlines() if line.strip()]


def upload_training_code(api, code_repo: str) -> str:
    """Téléverse `scripts/training/*.py` et rend l'oid du commit créé.

    `delete_patterns=["*.py"]` n'est pas cosmétique : `upload_folder` ajoute et
    met à jour, il n'efface jamais. Un module supprimé en local survivrait dans
    le dépôt, serait téléchargé par le job, et ferait échouer l'empreinte à
    *chaque* lancement suivant. Un garde qui bloque tout est un garde qu'on
    finit par désactiver.

    L'oid rendu est toujours une révision valide, y compris quand rien n'a
    changé : `create_commit` renvoie alors le sha du dernier commit
    (huggingface_hub 0.36.2, « No files have been modified since last commit »).
    """
    api.create_repo(code_repo, repo_type="dataset", private=True, exist_ok=True)
    commit = api.upload_folder(
        folder_path=str(TRAINING_DIR),
        repo_id=code_repo,
        repo_type="dataset",
        allow_patterns=["*.py"],
        delete_patterns=["*.py"],
        commit_message="Recette d'entrainement pour un job HF",
    )
    return commit.oid


def build_job_env(
    *, code_repo, revision, digest, git_sha, smoke, rehearse=False, workdir=None
) -> dict:
    env = {
        "OTAKU_CODE_REPO": code_repo,
        "OTAKU_CODE_REVISION": revision,
        "OTAKU_CODE_DIGEST": digest,
        "OTAKU_CODE_GIT_SHA": git_sha,
    }
    if workdir:
        env["OTAKU_WORKDIR"] = workdir
    if smoke:
        env["SMOKE"] = "1"
    if rehearse:
        env["REHEARSE_CHECKPOINT"] = "1"
    unknown = set(env) - set(JOB_ENV_KEYS)
    assert not unknown, f"variable hors liste blanche : {sorted(unknown)}"
    return env


def build_command(hf_executable, *, flavor, timeout, detach, job_env) -> list:
    """La ligne `hf jobs uv run`.

    Le script est en DERNIER : `script_args` est déclaré `nargs="..."` dans le
    CLI, donc tout ce qui le suit lui serait passé en argument au lieu d'être
    lu comme option du job.
    """
    command = [
        hf_executable,
        "jobs",
        "uv",
        "run",
        "--flavor",
        flavor,
        "--timeout",
        timeout,
    ]
    for key in JOB_ENV_KEYS:
        if key in job_env:
            command += ["--env", f"{key}={job_env[key]}"]
    # Sans valeur : le CLI lit HF_TOKEN dans son propre environnement.
    command += ["--secrets", "HF_TOKEN"]
    if detach:
        command.append("-d")
    command.append(str(ENTRYPOINT))
    return command


def _hours(timeout: str) -> float:
    """`"40h"` -> 40.0. Sert au garde qui compare fumée et run réel."""
    units = {"s": 1 / 3600, "m": 1 / 60, "h": 1.0, "d": 24.0}
    value, unit = timeout[:-1], timeout[-1].lower()
    if unit not in units:
        return float(timeout) / 3600
    return float(value) * units[unit]


def _hf_executable() -> str:
    local = REPO_ROOT / ".venv" / "Scripts" / "hf"
    for candidate in (local, local.with_suffix(".exe")):
        if candidate.exists():
            return str(candidate)
    return "hf"


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--smoke",
        action="store_true",
        help="5 pas + une evaluation : la repetition generale du run de 25 h",
    )
    parser.add_argument(
        "--rehearse-checkpoint",
        action="store_true",
        help=(
            "repetition du chemin de SAUVEGARDE : 2 pas, une sauvegarde a "
            "chaque pas, vraie publication dans la vraie quarantaine. Existe "
            "parce que `_push_from_checkpoint`, hub_strategy='checkpoint' et "
            "hub_always_push=True n'ont JAMAIS tourne une seule fois -- la "
            "fumee ne publie rien et le run reel est mort a 7 h 18, avant le "
            "pas 250. Le mecanisme dont depend la survie d'un run de 35 h "
            "n'avait donc jamais ete exerce. Mesure : la poussee aboutit-elle, "
            "combien de temps elle prend, combien pese un checkpoint, et si "
            "last-checkpoint est reecrit ou accumule. LAISSE DES ARTEFACTS "
            "dans la quarantaine -- depot non valide par construction."
        ),
    )
    parser.add_argument("--flavor", default=DEFAULT_FLAVOR)
    parser.add_argument(
        "--timeout",
        default=None,
        help=f"defaut : {SMOKE_TIMEOUT} en fumee, {DEFAULT_TIMEOUT} sinon",
    )
    parser.add_argument("--code-repo", default=DEFAULT_CODE_REPO)
    parser.add_argument("--workdir", default=None)
    parser.add_argument(
        "--allow-dirty",
        action="store_true",
        help="lance malgre un arbre de travail sale (le SHA sera marque -sale)",
    )
    parser.add_argument(
        "--no-detach",
        action="store_true",
        help="reste attache et suit les logs (defaut : detache)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="imprime la commande sans rien televerser ni lancer",
    )
    args = parser.parse_args(argv)
    # L'exclusion tombe ICI, avant tout travail : `--smoke` DESACTIVE la
    # publication (push_to_hub=not SMOKE) et la repetition en depend
    # entierement. Les demander ensemble donnerait un job qui tourne pour rien.
    if args.smoke and args.rehearse_checkpoint:
        parser.error(
            "--smoke et --rehearse-checkpoint sont contradictoires : la fumee "
            "DESACTIVE la publication et la repetition en depend entierement. "
            "Choisir l'un des deux."
        )
    return args


def main(argv=None, *, api=None, git_runner=None, runner=None, env_file=None) -> int:
    args = parse_args(argv)
    git_runner = _git if git_runner is None else git_runner
    runner = subprocess.run if runner is None else runner
    values = load_env_file() if env_file is None else dict(env_file)

    token = values.get("HF_TOKEN")
    if not token:
        raise SystemExit(
            "HF_TOKEN introuvable dans le .env. Le jeton d'ecriture MissawB "
            "n'est pas celui du CLI de ce poste (svc-n8n, lecture seule) : "
            "sans lui, le job irait au bout puis echouerait a la publication."
        )

    sha = head_sha(git_runner)
    dirty = dirty_training_sources(git_runner)
    if dirty and not args.allow_dirty:
        raise SystemExit(
            "Arbre de travail sale sur le code qui part dans le job :\n  "
            + "\n  ".join(dirty)
            + f"\n\nLe job afficherait le SHA {sha[:12]}, dont le contenu n'est "
            "PAS celui qui tournerait. Commiter, ou assumer le decalage avec "
            "--allow-dirty (le SHA sera alors marque `-sale`)."
        )
    if dirty:
        sha = f"{sha}-sale"

    if args.smoke and args.rehearse_checkpoint:
        parser_error = (
            "--smoke et --rehearse-checkpoint sont contradictoires : la fumee "
            "DESACTIVE la publication (push_to_hub=not SMOKE) et la "
            "repetition en depend entierement. Choisir l'un des deux."
        )
        raise SystemExit(parser_error)

    timeout = args.timeout or (
        SMOKE_TIMEOUT
        if args.smoke
        else (REHEARSAL_TIMEOUT if args.rehearse_checkpoint else DEFAULT_TIMEOUT)
    )
    digest = code_digest(TRAINING_DIR)

    if args.dry_run:
        preview = build_job_env(
            code_repo=args.code_repo,
            revision="<oid du televersement>",
            digest=digest,
            git_sha=sha,
            smoke=args.smoke,
            rehearse=args.rehearse_checkpoint,
            workdir=args.workdir,
        )
        command = build_command(
            _hf_executable(),
            flavor=args.flavor,
            timeout=timeout,
            detach=not args.no_detach,
            job_env=preview,
        )
        print("DRY RUN -- rien n'est televerse, rien n'est lance.")
        print(f"  empreinte de {TRAINING_DIR} : {digest}")
        print("  " + " ".join(command))
        return 0

    if api is None:  # pragma: no cover - le vrai client n'apparait pas en test
        from huggingface_hub import HfApi

        api = HfApi(token=token)

    revision = upload_training_code(api, args.code_repo)
    job_env = build_job_env(
        code_repo=args.code_repo,
        revision=revision,
        digest=digest,
        git_sha=sha,
        smoke=args.smoke,
        rehearse=args.rehearse_checkpoint,
        workdir=args.workdir,
    )
    command = build_command(
        _hf_executable(),
        flavor=args.flavor,
        timeout=timeout,
        detach=not args.no_detach,
        job_env=job_env,
    )

    print(f"Code televerse : {args.code_repo}@{revision}")
    print(f"  empreinte     : {digest}")
    print(f"  SHA git       : {sha}")
    print(f"  flavor        : {args.flavor}   timeout : {timeout}")
    print("  " + " ".join(command))

    environ = os.environ.copy()
    environ.update(values)
    result = runner(command, env=environ)
    return result.returncode


if __name__ == "__main__":
    raise SystemExit(main())
