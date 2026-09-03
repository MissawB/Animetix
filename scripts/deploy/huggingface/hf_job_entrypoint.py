#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# # EPINGLAGE STRICT, ET IL N'EST PAS NEGOCIABLE PAR CONFORT.
# # Ces lignes disaient "trl>=0.20" : uv resolvait donc la DERNIERE version
# # publiee, un nombre qui change tout seul entre deux lancements. Le run de
# # fumee du 2026-09-01 est mort sur SFTConfig(warmup_ratio=...) -- l'argument
# # avait disparu de transformers 5.x. Voir la section EPINGLAGE du docstring
# # avant de desserrer quoi que ce soit ici.
# # POURQUOI torchvision, QUE PERSONNE N'IMPORTE.
# # La base est MULTIMODALE. SFTTrainer appelle AutoProcessor.from_pretrained,
# # qui passe par video_processing_auto et instancie Qwen3VLVideoProcessor --
# # alors que l'entrainement est purement textuel et ne verra jamais une image
# # ni une video. Sans torchvision, le job meurt en ImportError APRES le
# # chargement des poids de depart : mesure sur L40S le 2026-09-02,
# # `Qwen3VLVideoProcessor requires the Torchvision library`. 0.28.0 est la
# # version compatible avec torch 2.13.0, mesuree par job CPU.
# # AUCUN `import torchvision` n'existe dans le depot. Ne pas en conclure
# # qu'elle est inutile : c'est exactement le nettoyage qui rendrait le job
# # mortel en laissant la suite verte. Garde :
# # tests/deploy/test_hf_job_stack_pinning.py, les trois tests `..._pin...`.
# dependencies = [
#     "trl==1.12.0",
#     "peft==0.20.0",
#     "transformers==5.16.1",
#     "accelerate==1.14.0",
#     "datasets==5.0.1",
#     "trackio==0.37.0",
#     "bitsandbytes==0.50.2",
#     "torch==2.13.0",
#     # video processor d'une base multimodale, cf. la note ci-dessus
#     "torchvision==0.28.0",
#     "huggingface-hub==1.29.0",
#     "safetensors==0.8.0",
# ]
# ///
"""Point d'entree autonome de l'entrainement Otaku sur Hugging Face Jobs.

CE FICHIER EST EN ASCII PUR, ET CE N'EST PAS UN CHOIX DE STYLE.
`hf jobs uv run` televerse le script en le lisant ainsi (huggingface_hub
0.36.2, `HfApi._create_uv_command_env_and_secrets`) :

    with open(script_path, "r") as f:
        script_content = f.read()
    ... upload_file(path_or_fileobj=script_content.encode(), ...)

`open(..., "r")` sans `encoding` prend l'encodage de la locale : cp1252 sur le
poste de developpement (mesure le 2026-09-01,
`locale.getpreferredencoding(False)`). Un fichier UTF-8 accentue y est decode
en Latin-1 etendu puis RE-ENCODE en UTF-8 : le job recoit alors un fichier
different de celui du depot, sans la moindre erreur. Tant que le fichier n'a
aucun octet au-dessus de 127, la conversion est l'identite. D'ou le francais
sans accents ci-dessous, et le garde
tests/deploy/test_hf_job_entrypoint.py::test_the_entrypoint_is_pure_ascii.

POURQUOI CE FICHIER EXISTE.
`scripts/training/train_otaku_qwen38.py` importe quatre modules FRERES
(`base_quantization`, `held_out`, `hub_repos`, puis `check_adapter_sane` apres
`trainer.train()`). Or `hf jobs uv run` ne televerse QUE le fichier nomme :
mesure en payant un job CPU, le conteneur ne contient que
`/tmp/script.py`, `termination-log` et un lock uv. Le job mourrait en
`ModuleNotFoundError` a la ligne 166 -- ou, pire, a la ligne 461 pour
`check_adapter_sane`, c'est-a-dire APRES 25 h de GPU deja payees, en emportant
le garde NaN avec lui.

Les modules voyagent donc par un DEPOT DE CODE sur le Hub, televerse par
scripts/deploy/huggingface/launch_otaku_training.py juste avant le lancement.

CE QUE CETTE ARCHITECTURE INTRODUIT, ET COMMENT ON LE FERME.
Un depot de code est une piece mobile : perime, il ferait entrainer une
ANCIENNE recette, en silence, pendant 25 heures. Deux verrous, dans cet ordre :

1. LA REVISION EST EPINGLEE. Le lanceur passe l'oid du commit que son
   televersement vient de creer ; on telecharge CE commit, pas `main`. C'est
   exactement la discipline que huggingface_hub s'applique a lui-meme pour le
   script d'entree (`.../resolve/{commit_hash}/{filename}`). Sans elle, deux
   lancements concurrents se voleraient leur code.

2. L'EMPREINTE EST RECALCULEE ICI. Le lanceur mesure une empreinte sha256 des
   octets qu'il televerse ; on la recalcule sur les octets recus et on refuse
   au premier ecart. Ce verrou-la ne fait confiance a RIEN de ce que le depot
   raconte sur lui-meme : un manifeste qui dirait "je suis le commit X"
   serait cru sur parole, une empreinte recalculee ne peut pas mentir. Il
   attrape aussi ce que l'epinglage seul laisse passer -- un fichier supprime
   en local mais survivant dans le depot (`upload_folder` n'efface rien de
   lui-meme), un televersement partiel, un depot edite a la main.

Le refus tombe AVANT `sys.path`, avant le premier import lourd, donc avant
toute allocation utile de GPU. Et le journal DIT quel code tourne : depot,
revision, empreinte, SHA git du checkout d'ou il sort.

EPINGLAGE : POURQUOI IL EST STRICT, ET CE QU'IL PROTEGE.
Le bloc PEP 723 ci-dessus fixe DIX versions exactes. Il disait auparavant
`trl>=0.20`, sans borne haute -- donc `uv` resolvait la derniere version
publiee au moment du lancement. Ce n'etait pas de la souplesse : c'etait une
recette differente a chaque lancement, sur un entrainement de 25 heures.
Mesure le 2026-09-01 : la pile ainsi resolue portait trl 1.12.0 et
transformers 5.16.1, quand le poste de developpement porte trl 0.12.1 et
transformers 4.57.6. DEUX SAUTS DE VERSION MAJEURE. Le run de fumee est mort
sur `SFTConfig.__init__() got an unexpected keyword argument 'warmup_ratio'`.

L'epinglage protege deux choses, et la seconde est la moins evidente :

1. La REPRODUCTIBILITE. Un run relance dans trois mois -- une reprise apres
   panne, une campagne de comparaison -- execute la meme recette.

2. LA VALIDITE DES FAITS PORTEURS. Quatre comportements de `transformers`
   fondent des decisions de la recette : quel depot recoit les checkpoints
   (`save_model()` publie de lui-meme), si une reprise en est vraiment une
   (`_push_from_checkpoint` exclut `checkpoint-*`), quand l'evaluation
   deborde (elle passe AVANT la sauvegarde), et si le `BitsAndBytesConfig`
   passe sert a quelque chose (il est ignore). Ces faits ont ete MESURES sur
   la pile ci-dessus. Desserrer l'epinglage, c'est garder les decisions en
   perdant les mesures qui les justifiaient -- et rien, dans le depot, ne le
   dirait.

Ce que l'epinglage ne fait PAS : prouver que ces faits sont encore vrais.
C'est le role de `verify_job_stack.py`, qui les re-mesure sur la pile reelle
pour le prix d'un job CPU. Le manifeste `job_stack.json` enregistre son
verdict, et `tests/deploy/test_hf_job_stack_pinning.py` garde le lien : bouger
un pin sans re-mesurer fait rougir la suite locale.

CE QUE LE SHA GIT FAIT ET NE FAIT PAS.
Il est journalise, pas verifie ici -- il n'a aucun sens dans un conteneur qui
n'a pas le depot git. C'est le lanceur qui le rend honnete, en refusant de
partir sur un arbre de travail sale (voir `dirty_training_sources` la-bas).
Une verification du SHA A CET ENDROIT serait du theatre : le job ne peut que
relire ce qu'on lui a dit. L'empreinte, elle, est une mesure.
"""

import hashlib
import os
import pathlib
import runpy
import sys

# Le fichier que le job execute reellement, une fois le code recupere.
TRAINING_SCRIPT = "train_otaku_qwen38.py"

# Repertoire de travail du job. `train_otaku_qwen38.py` ecrit
# `output_dir="otaku-qwen38-27b-adapter"` et le jeu retenu
# (`otaku-heldout.jsonl`) en chemins RELATIFS : sans ce chdir ils atterrissent
# dans le cwd du conteneur, dont rien ne garantit qu'il soit inscriptible ni
# ou il se trouve. On le choisit, absolu, et on le cree.
#
# On ne pose PAS HELD_OUT_PATH a la place : `held_out.held_out_path()` derive
# deja un nom DISTINCT en fumee (`otaku-heldout-smoke.jsonl`), et un chemin
# impose ici ecraserait cette distinction -- exactement le piege que
# scripts/training/held_out.py existe pour eviter.
DEFAULT_WORKDIR = "/tmp/otaku-training"

# Les variables sans lesquelles ce script ne sait pas quel code il fait
# tourner. Aucune n'a de valeur par defaut : un repli sur `main`, sur le
# depot de la derniere fois ou sur une empreinte vide rendrait le garde
# incapable d'echouer.
REQUIRED_ENV = (
    "OTAKU_CODE_REPO",
    "OTAKU_CODE_REVISION",
    "OTAKU_CODE_DIGEST",
    "OTAKU_CODE_GIT_SHA",
)


class CodeDriftError(SystemExit):
    """Le code a faire tourner n'est pas celui que le lanceur a mesure.

    Herite de SystemExit : sur un job, l'arret est le comportement voulu, et
    le message part sur stderr avec un code de sortie non nul.
    """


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
    value = (environ.get(name) or "").strip()
    if not value:
        raise SystemExit(
            f"{name} absente ou vide dans l'environnement du job. Ce script "
            "refuse de deviner : sans elle, il ne sait pas quel code il "
            "ferait tourner, et 25 h de GPU se paient sur une recette "
            "inconnue. Le lanceur "
            "(scripts/deploy/huggingface/launch_otaku_training.py) la pose."
        )
    return value


def _default_downloader(**kwargs):
    """Import differe : `main()` sous doublure ne doit rien exiger du reseau."""
    from huggingface_hub import snapshot_download

    return snapshot_download(**kwargs)


def _default_runner(script_path: str) -> None:
    """Execute la recette comme si elle etait le script principal.

    `run_name="__main__"` reproduit `uv run scripts/training/train_otaku_qwen38.py`
    a l'identique : le script n'a pas de garde `if __name__`, tout son corps
    s'execute, et ses imports freres marchent parce que le repertoire du code
    a ete mis en tete de sys.path juste avant.
    """
    runpy.run_path(script_path, run_name="__main__")


def main(environ=None, downloader=None, runner=None) -> int:
    environ = os.environ if environ is None else environ
    downloader = _default_downloader if downloader is None else downloader
    runner = _default_runner if runner is None else runner

    repo = _required(environ, "OTAKU_CODE_REPO")
    revision = _required(environ, "OTAKU_CODE_REVISION")
    expected = _required(environ, "OTAKU_CODE_DIGEST")
    git_sha = _required(environ, "OTAKU_CODE_GIT_SHA")
    workdir = (environ.get("OTAKU_WORKDIR") or "").strip() or DEFAULT_WORKDIR

    print("=" * 72)
    print("Otaku SFT -- provenance du code, AVANT toute allocation de GPU")
    print(f"  depot de code   : {repo}")
    print(f"  revision        : {revision}")
    print(f"  empreinte due   : {expected}")
    print(f"  SHA git annonce : {git_sha}")
    print("=" * 72)

    code_dir = downloader(
        repo_id=repo,
        repo_type="dataset",
        revision=revision,
        token=(environ.get("HF_TOKEN") or None),
        allow_patterns=["*.py"],
    )

    measured = code_digest(code_dir)
    if measured != expected:
        raise CodeDriftError(
            "DEPOT DE CODE DESYNCHRONISE -- le job s'arrete ici.\n"
            f"  empreinte attendue (mesuree par le lanceur) : {expected}\n"
            f"  empreinte recue    (mesuree sur {repo}@{revision[:12]}) : {measured}\n"
            f"  modules recus : {iter_code_files(code_dir)}\n"
            "Le code de ce depot n'est pas celui du checkout qui a lance le "
            "job. Entrainer quand meme, c'est payer 25 h de GPU sur une "
            "recette que personne n'a relue. Relancer via "
            "scripts/deploy/huggingface/launch_otaku_training.py, qui "
            "televerse le code et epingle sa revision dans le meme geste."
        )

    print(
        f"Code verifie : {len(iter_code_files(code_dir))} modules, empreinte {measured}"
    )
    print(f"  -> ce job fait tourner le checkout git {git_sha}")

    sys.path.insert(0, str(code_dir))
    os.makedirs(workdir, exist_ok=True)
    os.chdir(workdir)
    print(f"Repertoire de travail : {workdir}")

    runner(str(pathlib.Path(code_dir) / TRAINING_SCRIPT))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
