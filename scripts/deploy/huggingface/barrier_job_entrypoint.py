#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# # LA BARRIERE N'A BESOIN D'AUCUNE PILE ML.
# # evaluate_otaku_adapter.py et held_out.py n'importent que la bibliotheque
# # standard (argparse, json, math, pathlib, re, urllib) : ils PARLENT a Ollama
# # par HTTP, ils ne chargent pas de modele. La seule dependance est le client
# # du Hub, pour aller chercher le GGUF et les modules. Ajouter torch ici
# # ferait payer plusieurs minutes de resolution et 3 Go de roues pour rien.
# dependencies = [
#     "huggingface-hub==1.29.0",
# ]
# ///
"""Point d'entree autonome de la BARRIERE Otaku sur Hugging Face Jobs.

POURQUOI CE FICHIER EXISTE.
`scripts/training/export_otaku_adapter.sh` supposait une machine louee : il
convertit le GGUF, enregistre les tags Ollama et lance la barriere d'affilee.
Depuis que l'entrainement tourne sur HF Jobs, cette machine n'existe plus, et
le poste de developpement ne peut pas prendre le relais -- la barriere sert
DEUX modeles de 17,7 Go pour les comparer, quand ce poste a 8 Go de VRAM et
16 Go de RAM. Mesure le 2026-09-08, avant d'avoir telecharge quoi que ce soit.

La conversion GGUF, elle, tient sur le poste : convert_lora_to_gguf.py ne lit
du depot de base que la config et le tokenizer, jamais les poids. C'est donc
la seule etape restee locale ; ce job reprend a partir du GGUF, qu'il va
chercher en quarantaine.

CE FICHIER EST EN ASCII PUR, comme hf_job_entrypoint.py et pour la meme raison:
`hf jobs uv run` lit le script avec `open(path, "r")` sans encodage, donc dans
la locale du poste (cp1252 ici). Un accent partirait deforme, sans erreur.

CE QU'IL VERIFIE AVANT DE DEPENSER DU GPU.
La meme empreinte de code que l'entrainement, sur le meme depot et la meme
revision. Ce n'est pas de la symetrie decorative : le verdict de la barriere
n'a de sens que si le code qui juge est celui qui a entraine. Un
`evaluate_otaku_adapter.py` d'une autre revision mesurerait autre chose que ce
qui a ete produit, et personne ne le verrait.
"""

import hashlib
import os
import pathlib
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request

# La recette. Sa presence est ce qui rend l'empreinte utile -- voir code_digest.
TRAINING_SCRIPT = "train_otaku_qwen38.py"
# Ce que ce job lance, une fois les tags enregistres.
BARRIER_SCRIPT = "evaluate_otaku_adapter.py"
# La source unique du cadre Modelfile, partagee avec register_otaku_tag.sh.
MODELFILE_MODULE = "ollama_modelfile.py"

OLLAMA_URL = "http://127.0.0.1:11434"
# 120 s : l'installation ecrit un service systemd que le conteneur n'a pas, et
# `ollama serve` demarre ensuite en quelques secondes. Large, parce qu'un
# echec ici coute un job entier.
OLLAMA_READY_TIMEOUT = 120


class CodeDriftError(SystemExit):
    """Le code du job n'est pas celui du checkout qui l'a lance."""


# ---------------------------------------------------------------------------
# PROVENANCE DU CODE -- RECOPIE MOT POUR MOT DE hf_job_entrypoint.py.
#
# `hf jobs uv run` ne televerse QUE ce fichier : ce job ne peut donc rien
# importer du depot avant d'avoir telecharge le code, et il ne peut pas
# telecharger le code sans savoir en verifier l'empreinte. La copie est le prix
# de cet oeuf-et-poule.
#
# Les deux copies sont tenues EGALES par
# tests/deploy/test_barrier_job_entrypoint.py, qui compare les corps de
# fonction octet a octet. Sans ce garde, une correction de l'un ne suivrait pas
# dans l'autre et les deux jobs verifieraient des choses differentes en
# croyant faire pareil.
# ---------------------------------------------------------------------------


def iter_code_files(directory) -> list:
    """Les chemins relatifs (POSIX, tries) des modules Python de `directory`.

    `__pycache__` est exclu : il existe dans le checkout local et jamais dans
    ce que le Hub rend. L'inclure ferait diverger les deux cotes sans qu'un
    seul octet de recette ait bouge.
    """
    root = pathlib.Path(directory)
    names = []
    for path in root.rglob("*.py"):
        relative = path.relative_to(root)
        if "__pycache__" in relative.parts:
            continue
        names.append(relative.as_posix())
    return sorted(names)


def code_digest(directory) -> str:
    """Empreinte sha256 du CONTENU des modules de `directory`.

    Le nom, la taille et les octets de chaque fichier entrent dans le hachage,
    dans l'ordre trie : deplacer une ligne d'un module a l'autre change
    l'empreinte, ajouter ou retirer un fichier aussi.

    Refuse un repertoire sans `train_otaku_qwen38.py`. Sans ce refus, deux
    repertoires VIDES auraient la meme empreinte et le garde dirait "tout va
    bien" sur un televersement qui n'a rien televerse.
    """
    root = pathlib.Path(directory)
    names = iter_code_files(root)
    if TRAINING_SCRIPT not in names:
        raise CodeDriftError(
            f"{root} ne contient pas {TRAINING_SCRIPT} "
            f"(modules trouves : {names or 'aucun'}). Un repertoire sans la "
            "recette n'a pas d'empreinte utile : deux repertoires vides "
            "auraient la meme, et le garde approuverait un televersement qui "
            "n'a rien televerse."
        )
    digest = hashlib.sha256()
    for name in names:
        payload = (root / name).read_bytes()
        # Le NOM est hache, pas seulement les octets : renommer un module sans
        # toucher a son contenu casse `from held_out import ...` dans le job.
        digest.update(name.encode("utf-8"))
        digest.update(b"\0")
        # La longueur ne discrimine rien de plus (un nom de fichier ne peut pas
        # contenir d'octet nul, donc le cadrage est deja sans ambiguite) : elle
        # est la pour que ce cadrage reste explicite si les separateurs
        # changent un jour. Ce n'est pas un garde, et aucun test ne pretend le
        # contraire.
        digest.update(str(len(payload)).encode("ascii"))
        digest.update(b"\0")
        digest.update(payload)
    return digest.hexdigest()


def _required(environ: dict, name: str) -> str:
    """La variable, ou un refus qui NOMME ce qui manque.

    Aucun repli : un defaut silencieux ferait comparer le fine-tune a un tag
    que l'image ne sert plus, et le verdict porterait sur le mauvais temoin.
    """
    value = (environ.get(name) or "").strip()
    if not value:
        raise SystemExit(
            f"{name} absent de l'environnement du job. Ce job se lance par "
            "scripts/deploy/huggingface/launch_otaku_barrier.py, qui lit les "
            "valeurs dans deploy/Dockerfile.llm et les epingle."
        )
    return value


# ---------------------------------------------------------------------------
# OLLAMA
# ---------------------------------------------------------------------------


def _run(argv, **kwargs) -> subprocess.CompletedProcess:
    """Un sous-processus dont l'echec s'arrete ICI, avec sa sortie."""
    print("  $ " + " ".join(argv), flush=True)
    done = subprocess.run(argv, capture_output=True, text=True, **kwargs)
    if done.returncode != 0:
        print(done.stdout, flush=True)
        print(done.stderr, file=sys.stderr, flush=True)
        raise SystemExit(f"echec de `{' '.join(argv)}` (code {done.returncode})")
    return done


def ensure_zstd() -> None:
    """`zstd`, que l'installateur d'Ollama exige et que l'image n'a pas.

    MESURE, pas devine : le premier job de barriere (6a9fba87, 2026-09-08) est
    mort ici en une minute, apres avoir verifie l'empreinte et telecharge les
    artefacts. `ghcr.io/astral-sh/uv:python3.12-bookworm` ne porte pas zstd, et
    l'installateur rend :

        ERROR: This version requires zstd for extraction.

    Idempotent, et c'est ce qui compte : on ne touche a apt QUE si l'outil
    manque. Sur une image qui l'aurait deja -- ou qui n'aurait pas apt --
    lancer `apt-get` sans raison ferait echouer un job qui pouvait tourner.
    """
    if shutil.which("zstd"):
        print("  zstd : deja present", flush=True)
        return
    print("  zstd : absent, installation", flush=True)
    _run(["apt-get", "update", "-qq"])
    _run(["apt-get", "install", "-y", "--no-install-recommends", "zstd"])


def install_ollama(version: str) -> None:
    """Installe la version EPINGLEE, celle que l'image de service bake.

    Le pin n'est pas du zele : une version plus recente d'Ollama retombe en
    CPU, en silence, sur le driver de la carte servie en production (mesure,
    voir la memoire du projet). Mesurer l'adaptateur sur un Ollama plus recent
    que celui qui le servira mesurerait un autre systeme.
    """
    print(f"== Ollama {version} ==", flush=True)
    ensure_zstd()
    _run(
        ["sh", "-c", "curl -fsSL https://ollama.com/install.sh | sh"],
        env=dict(os.environ, OLLAMA_VERSION=version),
    )


def serve_ollama(timeout: int = OLLAMA_READY_TIMEOUT):
    """Lance le demon et ATTEND qu'il reponde. Rend le processus."""
    process = subprocess.Popen(
        ["ollama", "serve"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    deadline = time.time() + timeout
    while time.time() < deadline:
        if process.poll() is not None:
            raise SystemExit(
                f"`ollama serve` est mort avant d'ecouter (code {process.returncode})."
            )
        try:
            urllib.request.urlopen(f"{OLLAMA_URL}/api/tags", timeout=2).read()
            print(f"Ollama repond sur {OLLAMA_URL}", flush=True)
            return process
        except (urllib.error.URLError, OSError):
            time.sleep(1)
    process.kill()
    raise SystemExit(f"`ollama serve` n'a pas repondu sur {OLLAMA_URL} en {timeout} s.")


def register_tags(modelfile, base_tag: str, finetune_tag: str, gguf: str, workdir):
    """Enregistre le TEMOIN et le FINE-TUNE, puis RELIT ce qui a ete enregistre.

    Meme sequence que scripts/training/register_otaku_tag.sh, et pour les memes
    raisons -- elles sont ecrites en detail dans ce script. Les deux points qui
    justifient chaque ligne :

    - le temoin est RECREE avec le cadre de l'image, sans quoi la barriere
      compare deux modeles encadres differemment et toute difference de gabarit
      compte comme une divergence, ce qui desamorce la branche "Ollama ignore
      l'ADAPTER" du verdict ;
    - on relit par `ollama show --modelfile`, parce que `ollama create` sort en
      0 sur un Modelfile dont une erreur de quoting a avale le TEMPLATE, et
      qu'un tag sans ADAPTER sert la base nue sous un autre nom -- ce que la
      barriere ne lirait que comme "zero divergence".
    """
    workdir = pathlib.Path(workdir)

    print(f"== 0. Base {base_tag} ==", flush=True)
    _run(["ollama", "pull", base_tag])

    for tag, text, expect_adapter, name in (
        (base_tag, modelfile.stock_modelfile(base_tag), False, "temoin"),
        (
            finetune_tag,
            modelfile.finetune_modelfile(base_tag, gguf),
            True,
            "fine-tune",
        ),
    ):
        print(f"== {name} : {tag} ==", flush=True)
        path = workdir / f"Modelfile.{name}"
        path.write_text(text, encoding="utf-8")
        _run(["ollama", "create", tag, "-f", str(path)])
        effective = _run(["ollama", "show", tag, "--modelfile"]).stdout
        (workdir / f"Modelfile.{name}.effective").write_text(
            effective, encoding="utf-8"
        )
        problems = modelfile.missing_markers(effective, expect_adapter=expect_adapter)
        if problems:
            for problem in problems:
                print(f"  ECART: {problem}", file=sys.stderr, flush=True)
            raise SystemExit(
                f"le tag {tag} n'a pas ete enregistre comme demande -- la "
                "barriere mesurerait autre chose que l'adaptateur."
            )
        print(f"  {tag} : relu et conforme", flush=True)


def run_barrier(code_dir, stock_tag, finetune_tag, held_out, runner=None) -> int:
    """Lance la barriere en SOUS-PROCESSUS, avec ses imports freres accessibles.

    POURQUOI PYTHONPATH, ET PAS RIEN.
    `evaluate_otaku_adapter.py` fait `from held_out import ...` -- un import
    FRERE, qui suppose que le repertoire du script est dans `sys.path`. Le
    point d'entree de l'ENTRAINEMENT s'en sort sans rien poser parce qu'il
    execute sa recette EN PROCESSUS (`runpy.run_path`), apres un
    `sys.path.insert` : les deux partagent le meme interprete.

    Ici c'est un sous-processus, qui n'herite pas de `sys.path`. Mesure sur le
    job 6a9fbb5f (2026-09-08) : `ModuleNotFoundError: No module named
    'held_out'` -- APRES l'installation d'Ollama et le pull des 17,7 Go, donc
    au moment le plus cher du job.

    Le sous-processus est garde plutot que `runpy` parce que le CODE DE SORTIE
    est le verdict : `returncode` le rend directement, la ou un `runpy`
    obligerait a rattraper un SystemExit et a en relire le code.
    """
    runner = subprocess.run if runner is None else runner
    command = [
        sys.executable,
        str(pathlib.Path(code_dir) / BARRIER_SCRIPT),
        "--stock",
        stock_tag,
        "--finetune",
        finetune_tag,
        "--held-out",
        held_out,
    ]
    env = dict(os.environ, PYTHONPATH=str(code_dir))
    return runner(command, env=env).returncode


def main(environ=None) -> int:
    environ = os.environ if environ is None else environ

    repo = _required(environ, "OTAKU_CODE_REPO")
    revision = _required(environ, "OTAKU_CODE_REVISION")
    expected = _required(environ, "OTAKU_CODE_DIGEST")
    git_sha = _required(environ, "OTAKU_CODE_GIT_SHA")
    quarantine = _required(environ, "OTAKU_QUARANTINE_REPO")
    ollama_version = _required(environ, "OLLAMA_VERSION")
    stock_tag = _required(environ, "OLLAMA_MODEL")
    workdir = environ.get("OTAKU_WORKDIR") or "/tmp/otaku-barrier"

    print("=" * 72)
    print("Otaku -- BARRIERE. Aucun depot canonique n'est ecrit par ce job.")
    print(f"  depot de code   : {repo}")
    print(f"  revision        : {revision}")
    print(f"  empreinte due   : {expected}")
    print(f"  SHA git annonce : {git_sha}")
    print(f"  quarantaine     : {quarantine}")
    print(f"  tag temoin      : {stock_tag}")
    print("=" * 72, flush=True)

    from huggingface_hub import hf_hub_download, snapshot_download

    token = environ.get("HF_TOKEN") or None

    code_dir = snapshot_download(
        repo_id=repo,
        repo_type="dataset",
        revision=revision,
        token=token,
        allow_patterns=["*.py"],
    )
    measured = code_digest(code_dir)
    if measured != expected:
        raise CodeDriftError(
            "DEPOT DE CODE DESYNCHRONISE -- le job s'arrete ici.\n"
            f"  empreinte attendue (mesuree par le lanceur) : {expected}\n"
            f"  empreinte recue    (mesuree sur {repo}@{revision[:12]}) : {measured}\n"
            f"  modules recus : {iter_code_files(code_dir)}\n"
            "Le code qui JUGE doit etre celui qui a entraine. Relancer via "
            "scripts/deploy/huggingface/launch_otaku_barrier.py."
        )
    print(f"Code verifie : empreinte {measured}", flush=True)
    print(f"  -> ce job fait tourner le checkout git {git_sha}", flush=True)

    sys.path.insert(0, str(code_dir))
    os.makedirs(workdir, exist_ok=True)
    os.chdir(workdir)

    import ollama_modelfile  # noqa: E402 -- disponible seulement apres le download

    # Le GGUF et le jeu retenu vivent en quarantaine : le disque du job
    # d'entrainement n'existe plus, et le GGUF a ete converti sur le poste.
    print(f"== Artefacts depuis {quarantine} ==", flush=True)
    gguf = hf_hub_download(
        repo_id=quarantine, filename="otaku-adapter.gguf", token=token
    )
    held_out = hf_hub_download(
        repo_id=quarantine, filename="otaku-heldout.jsonl", token=token
    )
    print(f"  GGUF       : {gguf}", flush=True)
    print(f"  jeu retenu : {held_out}", flush=True)

    install_ollama(ollama_version)
    serve_ollama()

    finetune_tag = f"otaku-{stock_tag}"
    register_tags(ollama_modelfile, stock_tag, finetune_tag, gguf, workdir)

    print("\n" + "=" * 72)
    print("LA BARRIERE")
    print("=" * 72, flush=True)
    returncode = run_barrier(code_dir, stock_tag, finetune_tag, held_out)
    # LE CODE DE SORTIE EST LE VERDICT, et il remonte tel quel : c'est lui que
    # `hf jobs` affichera. Le remplacer par 0 rendrait un NO-GO indiscernable
    # d'un GO dans l'etat du job.
    print(f"\nVerdict de la barriere : code {returncode}", flush=True)
    return returncode


if __name__ == "__main__":
    raise SystemExit(main())
