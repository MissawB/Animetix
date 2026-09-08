#!/usr/bin/env python3
"""Lance la BARRIERE Otaku sur Hugging Face Jobs.

    python scripts/deploy/huggingface/launch_otaku_barrier.py --dry-run
    python scripts/deploy/huggingface/launch_otaku_barrier.py

POURQUOI LA BARRIERE EST UN JOB.
`export_otaku_adapter.sh` enchainait conversion, enregistrement des tags et
barriere sur la machine d'entrainement. Cette machine n'existe plus -- HF Jobs
est ephemere -- et le poste de developpement ne peut pas la remplacer : la
barriere sert DEUX modeles de 17,7 Go pour les comparer, quand ce poste a 8 Go
de VRAM et 16 Go de RAM (mesure le 2026-09-08). La conversion GGUF, elle, y
tient et y reste : convert_lora_to_gguf.py ne lit du depot de base que la
config et le tokenizer.

CE QUE CE SCRIPT REUTILISE PLUTOT QUE DE LE RECOPIER.
Tout ce que le lanceur d'entrainement sait deja faire : refuser un checkout
sale, televerser `scripts/training/*.py` avec `delete_patterns`, mesurer
l'empreinte avec la MEME fonction que celle qui la recalcule dans le job. Une
seconde implementation de ces trois choses aurait fini par diverger de la
premiere, et l'empreinte n'aurait plus rien garde.

CE QU'IL AJOUTE.
Les deux valeurs que la barriere ne doit pas deviner : la version d'Ollama et
le tag temoin, LUS dans `deploy/Dockerfile.llm` et epingles dans
l'environnement du job. `evaluate_otaku_adapter.py` sait les lire lui-meme,
mais seulement quand le Dockerfile est a portee -- or le job ne recoit que des
`*.py`. Il retomberait donc sur ses valeurs de repli, avec un simple
avertissement sur stderr que 40 minutes de log noient. Un temoin errone ne
casse rien : il rend un verdict sur le mauvais modele.
"""

import argparse
import pathlib
import re
import subprocess
import sys

try:  # pragma: no cover - depend du mode de lancement
    from scripts.deploy.huggingface import (
        barrier_job_entrypoint as _entrypoint,
        env_file as _env_file,
        launch_otaku_training as _training,
    )
except ImportError:  # pragma: no cover - execution directe
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
    import barrier_job_entrypoint as _entrypoint
    import env_file as _env_file
    import launch_otaku_training as _training

REPO_ROOT = _env_file.project_root()
DOCKERFILE_LLM = REPO_ROOT / "deploy" / "Dockerfile.llm"
ENTRYPOINT = pathlib.Path(_entrypoint.__file__).resolve()

# La barriere sert deux modeles de 17,7 Go l'un apres l'autre. l40sx1 (48 Go)
# est la carte sur laquelle l'entrainement a tourne : elle les tient largement,
# et c'est la seule dont le comportement soit mesure dans ce projet.
DEFAULT_FLAVOR = "l40sx1"
# ~40 min attendues, dont l'essentiel est le pull des 17,7 Go. 2 h borne la
# facture d'un job qui se coincerait.
DEFAULT_TIMEOUT = "2h"

JOB_ENV_KEYS = (
    "OTAKU_CODE_REPO",
    "OTAKU_CODE_REVISION",
    "OTAKU_CODE_DIGEST",
    "OTAKU_CODE_GIT_SHA",
    "OTAKU_QUARANTINE_REPO",
    "OTAKU_WORKDIR",
    "OLLAMA_VERSION",
    "OLLAMA_MODEL",
)


def dockerfile_arg(name: str, dockerfile=DOCKERFILE_LLM) -> str:
    """La valeur d'un `ARG` de deploy/Dockerfile.llm. AUCUN repli.

    `evaluate_otaku_adapter.py` a un repli, et c'est justifie chez lui : il
    doit rester lancable hors du depot. Ici non -- ce script tourne dans le
    checkout, le Dockerfile est a portee, et un repli ne servirait qu'a
    epingler une valeur perimee dans un job qu'on paie.
    """
    text = dockerfile.read_text(encoding="utf-8")
    match = re.search(rf"^ARG {name}=(\S+)", text, re.MULTILINE)
    if match is None:
        raise SystemExit(
            f"ARG {name} introuvable dans {dockerfile}. La barriere doit "
            "comparer le fine-tune au modele que l'IMAGE sert ; sans cette "
            "valeur, son temoin serait devine."
        )
    return match.group(1)


def build_job_env(
    *,
    code_repo,
    revision,
    digest,
    git_sha,
    quarantine,
    ollama_version,
    stock_tag,
    workdir=None,
) -> dict:
    env = {
        "OTAKU_CODE_REPO": code_repo,
        "OTAKU_CODE_REVISION": revision,
        "OTAKU_CODE_DIGEST": digest,
        "OTAKU_CODE_GIT_SHA": git_sha,
        "OTAKU_QUARANTINE_REPO": quarantine,
        "OLLAMA_VERSION": ollama_version,
        "OLLAMA_MODEL": stock_tag,
    }
    if workdir:
        env["OTAKU_WORKDIR"] = workdir
    unknown = set(env) - set(JOB_ENV_KEYS)
    assert not unknown, f"variable hors liste blanche : {sorted(unknown)}"
    return env


def build_command(hf_executable, *, flavor, timeout, detach, job_env) -> list:
    """La ligne `hf jobs uv run`. Le script est en DERNIER (nargs='...')."""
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
    command += ["--secrets", "HF_TOKEN"]
    if detach:
        command.append("-d")
    command.append(str(ENTRYPOINT))
    return command


def parse_args(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--flavor", default=DEFAULT_FLAVOR)
    parser.add_argument("--timeout", default=DEFAULT_TIMEOUT)
    parser.add_argument("--code-repo", default=_training.DEFAULT_CODE_REPO)
    parser.add_argument(
        "--canonical-repo",
        default="MissawB/otaku-qwen38-27b-adapter",
        help="le depot CANONIQUE ; la quarantaine s'en derive",
    )
    parser.add_argument("--workdir", default=None)
    parser.add_argument(
        "--allow-dirty",
        action="store_true",
        help="lancer malgre des sources modifiees (le SHA sera marque -sale)",
    )
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--detach", action="store_true", default=True, dest="detach")
    return parser.parse_args(argv)


def main(argv=None, *, api=None, git_runner=None, runner=None, env_file=None) -> int:
    args = parse_args(argv)
    (env_file or _env_file.load_env_file)()

    git_runner = git_runner or _training._git
    runner = runner or subprocess.run

    # Le nom de la quarantaine se DERIVE du canonique, par le meme code que la
    # recette (scripts/training/hub_repos.py). Le recopier ici ferait promouvoir
    # depuis un depot que personne n'alimente au premier renommage.
    sys.path.insert(0, str(REPO_ROOT / "scripts" / "training"))
    from hub_repos import quarantine_repo  # noqa: E402

    quarantine = quarantine_repo(args.canonical_repo)

    # Le point d'entree de la BARRIERE voyage lui aussi : `hf jobs uv run` le
    # televerse depuis le disque. Sans lui dans la liste, une modification non
    # commitee partirait dans le job pendant que le SHA annonce autre chose.
    dirty = _training.dirty_training_sources(
        git_runner,
        extra_paths=("scripts/deploy/huggingface/barrier_job_entrypoint.py",),
    )
    git_sha = _training.head_sha(git_runner)
    if dirty and not args.allow_dirty:
        print("Sources modifiees, le lancement est refuse :", file=sys.stderr)
        for name in dirty:
            print(f"  {name}", file=sys.stderr)
        print(
            "  Committer, ou relancer avec --allow-dirty (le SHA sera marque).",
            file=sys.stderr,
        )
        return 1
    if dirty:
        git_sha += "-sale"

    ollama_version = dockerfile_arg("OLLAMA_VERSION")
    stock_tag = dockerfile_arg("OLLAMA_MODEL")

    if args.dry_run:
        digest = _training.code_digest(str(_training.TRAINING_DIR))
        job_env = build_job_env(
            code_repo=args.code_repo,
            revision="<oid du televersement>",
            digest=digest,
            git_sha=git_sha,
            quarantine=quarantine,
            ollama_version=ollama_version,
            stock_tag=stock_tag,
            workdir=args.workdir,
        )
        print("DRY RUN -- rien n'est televerse, rien n'est lance.")
        print(f"  quarantaine : {quarantine}")
        print(f"  temoin      : {stock_tag}   Ollama {ollama_version}")
        print(f"  empreinte   : {digest}")
        print(
            "  "
            + " ".join(
                build_command(
                    _training._hf_executable(),
                    flavor=args.flavor,
                    timeout=args.timeout,
                    detach=args.detach,
                    job_env=job_env,
                )
            )
        )
        return 0

    if api is None:
        from huggingface_hub import HfApi

        api = HfApi()

    revision = _training.upload_training_code(api, args.code_repo)
    digest = _training.code_digest(str(_training.TRAINING_DIR))
    job_env = build_job_env(
        code_repo=args.code_repo,
        revision=revision,
        digest=digest,
        git_sha=git_sha,
        quarantine=quarantine,
        ollama_version=ollama_version,
        stock_tag=stock_tag,
        workdir=args.workdir,
    )
    command = build_command(
        _training._hf_executable(),
        flavor=args.flavor,
        timeout=args.timeout,
        detach=args.detach,
        job_env=job_env,
    )
    result = runner(command)
    print(f"Code televerse : {args.code_repo}@{revision}")
    print(f"  empreinte     : {digest}")
    print(f"  SHA git       : {git_sha}")
    print(f"  quarantaine   : {quarantine}")
    print(f"  temoin        : {stock_tag}   Ollama {ollama_version}")
    print(f"  flavor        : {args.flavor}   timeout : {args.timeout}")
    return getattr(result, "returncode", 0)


if __name__ == "__main__":
    raise SystemExit(main())
