#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# # EPINGLAGE STRICT : les memes dix versions que
# # scripts/deploy/huggingface/hf_job_entrypoint.py, dont le docstring dit
# # pourquoi. Ce bloc-ci est INERTE sur HF Jobs (uv ne lit que celui du
# # fichier LANCE) mais actif pour un `uv run` local. Les laisser diverger,
# # c'est faire repeter au run local une autre recette que celle du job --
# # exactement le defaut que le run de fumee du 2026-09-01 a paye.
# # tests/deploy/test_hf_job_stack_pinning.py garde l'egalite des deux blocs.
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
#     "bitsandbytes==0.50.2",
#     "torch==2.13.0",
#     # video processor d'une base multimodale, cf. la note ci-dessus
#     "torchvision==0.28.0",
#     "huggingface-hub==1.29.0",
#     "safetensors==0.8.0",
# ]
# ///
"""QLoRA SFT of the Otaku expert adapter on Qwen3.8-27B.

Use `uv run`, NOT a bare `python`: the dependencies above live in a PEP 723
`# /// script` block, which only uv honours. A bare `python` on a fresh box
dies in `ModuleNotFoundError: torch` -- after the probe has already pulled
18 GB.

    HF_TOKEN=... SMOKE=1 uv run scripts/training/train_otaku_qwen38.py   # fumee
    HF_TOKEN=... uv run scripts/training/train_otaku_qwen38.py           # reel

    hf jobs uv run --flavor a100-large --timeout 40h --secrets HF_TOKEN \\
        scripts/training/train_otaku_qwen38.py                           # HF Jobs

LA PLATEFORME EST EPHEMERE, ET CA COMMANDE LA RECETTE DE PUBLICATION.
Sur Hugging Face Jobs, tout ce qui n'est pas pousse sur le Hub disparait a la
fin du job -- c'est ecrit noir sur blanc dans
scripts/deploy/huggingface/hf_train_qwen35.py, et c'est la raison pour
laquelle la recette d'origine publiait a chaque sauvegarde. Un crash ou un
depassement de `--timeout` a l'heure 20 d'un run de 15 a 40 h perdrait les
20 heures : aucun checkpoint ne survit a la machine.

La correction du 2026-08-27 (`push_to_hub=False`, une seule publication apres
le garde) etait juste pour une VM louee, ou les checkpoints survivent sur
disque. Sur un job ephemere, elle transforme chaque panne en perte totale.

D'ou DEUX depots, et la separation est tout le mecanisme :

- QUARANTAINE (`hub_repos.quarantine_repo(HUB_MODEL_ID)`) : `push_to_hub=True`,
  `hub_strategy="checkpoint"`. Les checkpoints y vont PENDANT l'entrainement,
  avec l'etat de l'optimiseur, donc une reprise en est vraiment une. Rien n'y
  est promis, et sa carte le dit. Le garde de sante ne la protege pas ; c'est
  le sens du mot quarantaine.
- CANONIQUE (`MissawB/otaku-qwen38-27b-adapter`) : CE SCRIPT NE L'ECRIT
  JAMAIS. Il n'est atteint que par scripts/training/export_otaku_adapter.sh,
  APRES le GO de la barriere d'evaluation -- la seule mesure qui regarde le
  COMPORTEMENT (corruption, exactitude, divergence d'avec le stock).

Le garde de sante garde donc son role entier : il arrete la chaine, donc il
protege le depot canonique, qui n'est atteint qu'au bout de cette chaine.

Two things this script used to get wrong, both of which silently produced an
adapter nobody could serve:

- It pushed to `otaku-qwen-7b-adapter`. The adapter published under that name is
  a LoRA on unsloth/Qwen2.5-7B-Instruct (see its adapter_config.json) -- a
  DIFFERENT base from the Qwen3.8-27B this script trains on. A LoRA is bound to
  its base's architecture, so the artifact could never be loaded onto the model
  the product actually serves. This run has its own, honestly named repo.
- `max_steps=100` made every run a smoke test. That is now opt-in via SMOKE=1.

Note on the base: the whole Qwen3.5/3.8 family is natively multimodal
(Qwen3_5ForConditionalGeneration) -- there is no text-only variant. Verified
2026-08-26 in `config.json` of `Qwen/Qwen3.8-27B`: architecture
`Qwen3_5ForConditionalGeneration`, 64 layers, 4 KV heads, head_dim 256. That is
fine for a text SFT: the vision tower uses fused `qkv`/`proj`/`linear_fc*`
modules, so the LoRA target_modules below (`q_proj`, `gate_proj`, ...) match
the language tower only and leave the vision encoder untouched.

LE POINT DE DEPART EST DEJA QUANTIFIE, et cela change deux choses.
La recette part de `unsloth/Qwen3.8-27B-unsloth-bnb-4bit` (22,4 Go) et non de
`Qwen/Qwen3.8-27B` (~54 Go de bf16 dont on ne garde qu'un quart). Le gain n'est
pas que du temps de telechargement : il conditionne l'acces aux plateformes
dont le stockage est contraint.

1. On ne lui repasse PAS de `BitsAndBytesConfig`. Quand le checkpoint porte
   deja un `quantization_config`, `from_pretrained` n'echoue pas et ne fusionne
   pas -- il IGNORE celui qu'on passe et garde celui du checkpoint, avec pour
   seule trace un `warnings.warn` (transformers/quantizers/auto.py,
   `merge_quantization_configs`). Une recette qui le passe quand meme decrit
   une quantification qui ne sera jamais appliquee. La decision vit dans
   `base_quantization.py`, qui la prend sur la config REELLE du depot ; le fait
   est re-mesure a chaque execution de tests/mlops/test_base_quantization.py.
2. La variable d'environnement s'appelle TRAIN_BASE_MODEL, pas BASE_MODEL.
   `BASE_MODEL` est deja pris : dans export_otaku_adapter.sh et
   probe_ollama_adapter.sh -- le probe LOUE ; le probe local a ses propres
   variables (ADAPTER_BASE_MODEL) et ne lit jamais celle-ci -- il designe le
   depot de poids PLEINS dont convert_lora_to_gguf.py lit la config et le
   tokenizer pour mapper les noms de tenseurs. Ce chemin-la ne
   bouge pas -- rien n'a prouve que le convertisseur accepte une config
   bnb-4bit, et le probe local qui a tranche le mecanisme l'a fait sur une
   config de poids pleins. Un seul nom pour deux depots, et un
   `export BASE_MODEL=` fait pour l'un s'appliquerait a l'autre en silence.

L'adaptateur produit ne change pas de forme pour autant : bitsandbytes remplace
`nn.Linear` par `bnb.nn.Linear4bit` SOUS LE MEME NOM
(transformers/integrations/bitsandbytes.py, `_replace_with_bnb_linear` :
`model._modules[name] = bnb.nn.Linear4bit(...)`), donc `target_modules` matche
a l'identique et les cles de `adapter_model.safetensors` sont les memes.

CE QUI EST PUBLIE PENDANT L'ENTRAINEMENT, ET CE QUE CE N'EST PAS.
Tout ce que ce script pousse va en QUARANTAINE, y compris avant le garde de
sante : c'est voulu. Un checkpoint NaN en quarantaine est une trace, pas un
artefact -- il permet de reprendre, de diagnostiquer, et de ne pas repayer 20 h
de GPU. Ce projet a deja laisse un adaptateur corrompu publie pendant des
mois parce que rien, sur le depot, ne disait ce qu'il valait : la carte de la
quarantaine le dit maintenant en premiere ligne (hub_repos.quarantine_readme).

« Rien n'est publie avant le GO » redevient vrai du depot canonique -- au sens
strict, verifie en executant l'export sous doublures
(tests/mlops/test_quarantine_promotion.py).

"""

import json
import os

import torch
from datasets import load_dataset
from huggingface_hub import HfApi
from peft import LoraConfig
from transformers import AutoConfig
from trl import SFTConfig, SFTTrainer

TRAIN_BASE_MODEL = os.getenv("TRAIN_BASE_MODEL", "unsloth/Qwen3.8-27B-unsloth-bnb-4bit")
# Refus, pas repli silencieux (voir le point 2 du docstring). Poser BASE_MODEL
# ici exprime une intention qu'on ne peut pas deviner : l'ancien nom de CETTE
# variable, ou le depot de poids pleins que l'export consomme. Les deux ne
# designent plus le meme depot, et c'est la derniere etape ou l'ambiguite est
# encore lisible -- apres, elle se lit dans un GGUF converti sur la mauvaise
# config.
if os.getenv("BASE_MODEL"):
    raise SystemExit(
        "BASE_MODEL est pose dans l'environnement, et ce script ne le lit "
        "plus : son point de depart s'appelle TRAIN_BASE_MODEL. BASE_MODEL "
        "designe, pour scripts/training/export_otaku_adapter.sh et "
        "probe_ollama_adapter.sh, le depot de poids PLEINS dont "
        "convert_lora_to_gguf.py lit la "
        "config -- un autre depot depuis que l'entrainement part du 4-bit. "
        "Renommer l'intention avant de relancer."
    )
DATASET = os.getenv("DATASET", "MissawB/otaku-expert-dataset")
# Le depot CANONIQUE. Ce script ne l'ecrit jamais : il n'est ici que pour
# nommer la destination d'apres-GO dans la carte de quarantaine, et pour en
# deriver le nom du depot de quarantaine (voir juste en dessous).
HUB_MODEL_ID = os.getenv("HUB_MODEL_ID", "MissawB/otaku-qwen38-27b-adapter")
# A smoke run proves the model loads, the collator accepts our text-only
# samples and a step runs -- before committing to the 25h real run. On a
# rented-by-the-hour box the hour is paid either way; what SMOKE buys is not
# money, it is catching a load/collator/config failure before those 25h start.
SMOKE = os.getenv("SMOKE", "").strip().lower() in ("1", "true", "yes")

# REPETITION DU CHEMIN DE SAUVEGARDE. Ce n'est PAS une fumee : elle PUBLIE,
# dans la vraie quarantaine, avec les memes hub_* et les memes droits que le
# run reel. Seules les PERIODES changent -- deux pas, une sauvegarde a chaque
# pas. Voir checkpoint_rehearsal.py pour ce qu'elle mesure et pourquoi elle
# existe : au 2026-09-03, `_push_from_checkpoint`, `hub_strategy="checkpoint"`
# et `hub_always_push=True` n'avaient jamais tourne une seule fois.

# Import FRERE (voir la note detaillee sur check_adapter_sane en fin de
# fichier : ce script tourne en execution directe, sys.path[0] est
# scripts/training et il n'existe aucun __init__.py).
#
# Le jeu retenu est le PREMIER element de la barriere d'evaluation (spec §2).
# Son nom, sa taille minimale et le nom de son producteur vivent dans
# held_out.py, importe AUSSI par evaluate_otaku_adapter.py : une seule source,
# pas deux constantes qu'un garde regex doit maintenir egales.
from base_quantization import (  # noqa: E402
    TRAINING_COMPUTE_DTYPE_NAME,
    build_model_init_kwargs,
    compute_dtype_mismatch,
    force_compute_dtype,
    quantized_compute_dtypes,
)
from checkpoint_rehearsal import (  # noqa: E402
    REHEARSAL_MAX_STEPS,
    REHEARSAL_SAVE_STEPS,
    build_probe,
    format_rehearsal_report,
    rehearsing,
)
from divergence_guard import (  # noqa: E402
    DivergenceAbort,
    build_divergence_guard,
    selftest as divergence_selftest,
)
from held_out import HELD_OUT_REPO, held_out_path, refuse_to_clobber  # noqa: E402

# Le nom de la quarantaine se DERIVE du depot canonique, dans un seul fichier.
# Recopie ici, il divergerait au premier renommage de HUB_MODEL_ID -- et
# l'export promouvrait depuis un depot que personne n'alimente, sans qu'aucune
# erreur ne parle.
from hub_repos import publish_quarantine_readme, quarantine_repo  # noqa: E402

QUARANTINE_REPO = quarantine_repo(HUB_MODEL_ID)

# LE GARDE DE DIVERGENCE SE PROUVE AVANT LE GPU, PAS PENDANT LA PANNE.
# Sa branche d'arret ne s'execute sur aucun run sain : elle ne serait exercee
# que le jour ou l'on en depend. Ce test tourne ici, dans l'image du job, avec
# le `transformers` reellement installe -- il coute des microsecondes et
# echoue bruyamment si le protocole `TrainerCallback` a bouge entre deux
# majeures (ce qui est arrive a `warmup_ratio` le 2026-09-01, en silence).
print(divergence_selftest())

# La periode de sauvegarde du RUN REEL, nommee une fois. La repetition la
# raccourcit pour tourner en minutes, mais son rapport juge la duree des
# poussees contre CELLE-CI : c'est la periode qui compte.
REAL_SAVE_STEPS = 50

REHEARSAL = rehearsing()
if REHEARSAL and SMOKE:
    raise SystemExit(
        "SMOKE et REHEARSE_CHECKPOINT sont contradictoires : la fumee "
        "DESACTIVE la publication (push_to_hub=not SMOKE) et la repetition "
        "en depend entierement. Choisir l'un des deux."
    )

# Chemin DISTINCT en fumee. `probe_ollama_adapter.sh` lance ce script en
# SMOKE=1, et le jeu retenu d'un run de fumee n'en est pas un : c'est un split
# de `dataset.select(range(256))`, donc cinq exemples tires des lignes
# D'ENTRAINEMENT. Ecrits au chemin du vrai jeu retenu, ils l'ecrasent -- et
# rejouer le probe apres le run reel transformerait la barriere en cinq
# questions apprises par coeur.
HELD_OUT_PATH = held_out_path(SMOKE, os.getenv("HELD_OUT_PATH"))

# Le CLI `hf` de ce poste est authentifie en svc-n8n (lecture seule). Le jeton
# d'ecriture MissawB ne vit que dans l'environnement. On le lit ICI et on le
# passe explicitement a TRL : sans ca, push_to_hub echoue a la FIN d'un
# entrainement de 25 h deja paye.
HF_TOKEN = os.getenv("HF_TOKEN")
if not SMOKE and not HF_TOKEN:
    raise SystemExit(
        "HF_TOKEN absent. L'entrainement irait au bout puis echouerait a la "
        "publication. Exporte le jeton d'ecriture MissawB avant de lancer."
    )

print(f"Otaku SFT — base={TRAIN_BASE_MODEL} dataset={DATASET} smoke={SMOKE}")

# Config SEULE (quelques Ko), avant le telechargement du dataset : c'est elle
# qui dit si le point de depart porte deja sa quantification, et c'est
# exactement le fait que `from_pretrained` lira ensuite
# (`pre_quantized = hasattr(config, "quantization_config")`). Le lire ici plutot
# que de le deduire du nom du depot evite qu'un depot mal nomme fasse mentir la
# recette.
base_config = AutoConfig.from_pretrained(
    TRAIN_BASE_MODEL, trust_remote_code=True, token=HF_TOKEN
)
# LE DTYPE DE CALCUL DU CHECKPOINT, CORRIGE EN PLACE -- c'est la panne du
# 2026-09-04. `unsloth/Qwen3.8-27B-unsloth-bnb-4bit` annonce float16 la ou
# `Qwen/Qwen3.8-27B` est nativement bfloat16 ; les matmuls quantifies
# tournaient donc en fp16 pendant que tout le reste etait en bf16, et
# `bf16=True` ne monte aucun GradScaler pour rattraper un depassement fp16.
# Voir force_compute_dtype pour le detail et pour pourquoi on CORRIGE cette
# config plutot que d'en passer une autre (elle serait ignoree).
previous_compute_dtype = force_compute_dtype(base_config)
model_init_kwargs = build_model_init_kwargs(base_config, torch.bfloat16)
if previous_compute_dtype is not None:
    # `config=` est ce qui donne son sens a la correction : sans lui,
    # `from_pretrained` relirait la config du depot et retrouverait float16.
    model_init_kwargs["config"] = base_config
    print(
        f"Dtype de calcul 4-bit : {previous_compute_dtype} annonce par le "
        f"checkpoint -> force a {TRAINING_COMPUTE_DTYPE_NAME}"
    )
print(
    "Point de depart : "
    + (
        "checkpoint deja quantifie, aucun BitsAndBytesConfig repasse"
        if "quantization_config" not in model_init_kwargs
        else "poids pleins, quantification 4-bit NF4 a la volee"
    )
)

SYSTEM_FR = (
    "Tu es Animetix, un expert absolu de la culture otaku, des mangas et des "
    "anime japonais. Tu reponds de maniere tres complete et precise en francais."
)
SYSTEM_EN = (
    "You are Animetix, an absolute expert in otaku culture, Japanese manga and "
    "anime. You answer in a very comprehensive and precise manner in English."
)

dataset = load_dataset(DATASET, split="train")
print(f"Dataset loaded: {len(dataset)} examples.")


def to_messages(item):
    """Conversational format: TRL applies the model's chat template itself.

    The previous version pre-rendered the template into a `text` field. Letting
    TRL do it keeps us compatible with the VLM collator this base requires.
    """
    system = SYSTEM_EN if item.get("language") == "English" else SYSTEM_FR
    messages = [{"role": "system", "content": system}]

    if item.get("turns"):
        for turn in item["turns"]:
            messages.append({"role": "user", "content": turn["user"]})
            messages.append({"role": "assistant", "content": turn["assistant"]})
    else:
        user_content = item["instruction"]
        if item.get("input"):
            label = "Context" if item.get("language") == "English" else "Contexte"
            user_content = f"{item['instruction']}\n\n{label} : {item['input']}"
        messages.append({"role": "user", "content": user_content})
        messages.append({"role": "assistant", "content": item["output"]})

    return {"messages": messages}


if SMOKE:
    dataset = dataset.select(range(256))

dataset = dataset.map(to_messages, remove_columns=dataset.column_names)
split = dataset.train_test_split(test_size=0.02, seed=42)
train_dataset, eval_dataset = split["train"], split["test"]
print(f"   train={len(train_dataset)}  eval={len(eval_dataset)}")

# Le passer au seul `eval_dataset` de TRL ne le rend accessible a PERSONNE une
# fois le run termine : la barriere de la Task 3 en avait besoin et retombait
# sur trois questions codees en dur. On le persiste donc a cote de
# l'adaptateur. Ecrit AVANT l'entrainement : si le run casse en cours, le jeu
# retenu existe deja et une reprise sur checkpoint reste evaluable.
#
# Second filet AVANT d'ouvrir le fichier en ecriture : si quelqu'un pose
# HELD_OUT_PATH a la main sur le chemin d'un vrai jeu retenu, 788 exemples ne
# se laissent pas remplacer par les 5 d'un run de fumee.
refuse_to_clobber(HELD_OUT_PATH, len(eval_dataset))
with open(HELD_OUT_PATH, "w", encoding="utf-8") as fh:
    for row in eval_dataset:
        fh.write(json.dumps(row, ensure_ascii=False) + "\n")
print(f"   jeu retenu persiste dans {HELD_OUT_PATH}")

hf_api = HfApi(token=HF_TOKEN)

# --- QUARANTAINE : le depot existe et se denonce AVANT le premier pas ------
#
# Le creer ici, et pas au premier `_push_from_checkpoint`, n'est pas une
# coquetterie. Si transformers le cree lui-meme a l'heure 4, il le cree NU :
# un depot qui contient `adapter_model.safetensors` et rien qui dise ce qu'il
# vaut. C'est exactement la forme sous laquelle un adaptateur corrompu est
# reste utilisable pendant des mois dans ce projet. Et si le job meurt a
# l'heure 3, c'est cette carte-la -- la seule -- qui survit avec les poids.
#
# Le jeu retenu part avec : il est ecrit sur le disque de la machine
# d'entrainement, lui aussi ephemere. Sans lui, la barriere lancee ailleurs
# s'arrete en HeldOutUnusable APRES la conversion GGUF.
if not SMOKE:
    hf_api.create_repo(QUARANTINE_REPO, repo_type="model", private=True, exist_ok=True)
    publish_quarantine_readme(hf_api, HUB_MODEL_ID, QUARANTINE_REPO)
    if os.path.exists(HELD_OUT_PATH):
        hf_api.upload_file(
            path_or_fileobj=HELD_OUT_PATH,
            path_in_repo=os.path.basename(HELD_OUT_PATH),
            repo_id=QUARANTINE_REPO,
            repo_type="model",
            commit_message="Jeu retenu de la barriere d'evaluation",
        )
        # ET DANS SON PROPRE DEPOT, DANS LE MEME GESTE.
        #
        # Le jeu retenu n'a longtemps existe qu'en quarantaine -- un depot dont
        # le nom invite a la suppression, et dont la suppression a ete
        # proposee le 2026-09-08. Le perdre ne detruirait pas un artefact : il
        # detruirait la capacite a JUGER tous les suivants.
        #
        # Ecrit ICI et pas plus tard, parce qu'une copie faite a la main
        # DERIVE. Deux fichiers ecrits par le meme code au meme instant ne le
        # peuvent pas ; deux fichiers synchronises "quand on y pense" le font
        # toujours, et on ne s'en apercoit qu'en lisant un verdict rendu sur
        # l'ancienne version.
        #
        # PAS dans le depot canonique : un jeu d'evaluation publie a cote de
        # l'artefact qu'il juge invite le run suivant a s'entrainer dessus, et
        # un jeu retenu contamine ne mesure plus rien tout en ressemblant
        # exactement a un jeu sain.
        hf_api.create_repo(
            HELD_OUT_REPO, repo_type="dataset", private=True, exist_ok=True
        )
        hf_api.upload_file(
            path_or_fileobj=HELD_OUT_PATH,
            path_in_repo=os.path.basename(HELD_OUT_PATH),
            repo_id=HELD_OUT_REPO,
            repo_type="dataset",
            commit_message="Jeu retenu -- second domicile, ecrit par le meme run",
        )
        print(f"Jeu retenu aussi publie dans {HELD_OUT_REPO}")
    print(f"Quarantaine prete : {QUARANTINE_REPO} (contenu NON valide)")
# --- fin quarantaine ---

config = SFTConfig(
    output_dir="otaku-qwen38-27b-adapter",
    # LE MODELE ET LE TOKENIZER DOIVENT AVOIR LA MEME PERMISSION.
    # `model_init_kwargs` en porte deja un (build_model_init_kwargs), et il
    # l'emporte pour les POIDS : trl fait
    # `model_init_kwargs.setdefault("trust_remote_code", args.trust_remote_code)`.
    # Mais le processeur, lui, ne lit que la config :
    # `AutoProcessor.from_pretrained(..., trust_remote_code=args.trust_remote_code)`
    # (trl 1.12.0, sft_trainer.py -- le champ est apparu dans SFTConfig avec
    # cette version, a False par defaut). Sans cette ligne, la recette demande
    # du code distant pour les poids et le refuse pour le tokenizer : une
    # seule intention, deux reponses, et l'ecart ne se voit qu'au chargement,
    # sur un job deja parti.
    trust_remote_code=True,
    # PUBLICATION AUTOMATIQUE, ET ELLE VISE LA QUARANTAINE.
    #
    # `transformers` publie a deux endroits quand `push_to_hub` est vrai, tous
    # deux AVANT le garde de sante : a chaque checkpoint
    # (`_push_from_checkpoint`) et dans le `save_model()` explicite
    # (`_internal_call=False` -> `push_to_hub("Model save")`). C'est
    # precisement pour ca que `hub_model_id` n'est PAS le depot canonique : la
    # destination de tout ce qui part avant le verdict doit etre un depot dont
    # personne n'attend qu'il soit valide.
    #
    # La fumee ne pousse rien : elle tourne sans jeton d'ecriture
    # (probe_ollama_adapter.sh), et cinq pas d'entrainement n'ont rien a faire
    # dans la quarantaine.
    push_to_hub=not SMOKE,
    hub_model_id=QUARANTINE_REPO,
    hub_token=HF_TOKEN,
    # "checkpoint", PAS "every_save" -- et l'ecart n'est pas cosmetique.
    # `_push_from_checkpoint` envoie `output_dir` avec
    # `ignore_patterns=["_*", "checkpoint-*"]` : en `every_save`, ce qui atteint
    # le Hub, ce sont les seuls fichiers de modelisation. Ni `optimizer.pt`, ni
    # `scheduler.pt`, ni `trainer_state.json`, ni l'etat des RNG. Reprendre
    # depuis ca, c'est repartir avec les poids de l'adaptateur, un Adam remis a
    # zero et un scheduler de LR relance depuis le debut -- une reprise qui a
    # l'air d'en etre une. Seules CHECKPOINT et ALL_CHECKPOINTS poussent le
    # dossier complet ; CHECKPOINT l'ecrit sous `last-checkpoint`.
    hub_strategy="checkpoint",
    # `_push_from_checkpoint` RENONCE au push quand le precedent n'est pas
    # termine et que ceci est faux -- le defaut. Sur un dossier de checkpoint
    # de plusieurs Go, la quarantaine se retrouverait avec un etat plus vieux
    # que ce que le log laisse croire, sans un mot. On paie l'attente : c'est
    # le prix d'un checkpoint qui existe vraiment.
    hub_always_push=True,
    num_train_epochs=1,
    max_steps=5 if SMOKE else (REHEARSAL_MAX_STEPS if REHEARSAL else -1),
    # 27B en 4-bit sur A100 40 Go : le lot par device descend, l'accumulation
    # monte pour garder un lot effectif de 32.
    per_device_train_batch_size=1,
    # EXPLICITE, et egal au lot d'entrainement. Non pose, il retombe au defaut
    # de `transformers` : 8. Le lot d'entrainement est a 1 parce que la memoire
    # est tendue ; laisser celui d'evaluation a 8 fait deborder le SEUL chemin
    # qui materialise les logits de tout le lot d'un coup -- a max_length=4096
    # sur un vocabulaire de 152 k, un lot de 8 pese ~10 Go une fois upcaste en
    # fp32 par la loss. Et `transformers` EVALUE AVANT DE SAUVEGARDER : avec
    # eval_steps a 250, l'OOM tombe vers l'heure 7 -- et il tombait AVANT le
    # premier checkpoint tant que save_steps valait 250 lui aussi. Sept heures
    # payees, zero artefact : c'est exactement ce qui est arrive le
    # 2026-09-03, pour une autre panne. Voir save_steps plus bas.
    per_device_eval_batch_size=1,
    gradient_accumulation_steps=32,
    # Borne EXPLICITE. Sans elle, le pic memoire depend de l'exemple le plus
    # long du jeu : un debordement peut survenir des heures apres le depart, sur
    # un run paye a l'heure. 4096 n'est pas arbitraire -- c'est le `num_ctx` que
    # deploy/Dockerfile.llm sert (garde du budget VRAM : 256 Mio de KV MESURES
    # sur L4 a n_ctx 4096, et non les 1,0 Gio DERIVES que ce Dockerfile annonce
    # encore -- corrige avec l'etape de bake du second tag, voir la spec) ;
    # entrainer au-dela apprendrait des longueurs que le service ne peut pas
    # reproduire.
    max_length=4096,
    gradient_checkpointing=True,
    # 1e-4, ET C'EST UN CHOIX CONSERVATEUR -- PAS LE CORRECTIF D'UNE PANNE.
    #
    # Une version anterieure de ce commentaire disait « 2e-4 est une valeur de
    # recette 7B » et en faisait la cause de la divergence du 2026-09-04. C'est
    # FAUX, et la recherche du 2026-09-06 l'a etabli : Unsloth recommande 2e-4
    # y compris a cette taille (lora-hyperparameters-guide), et la cause etait
    # ailleurs -- fp16 dans les matmuls quantifies, bf16 partout ailleurs, sans
    # GradScaler. Voir base_quantization.force_compute_dtype.
    #
    # Ce qui reste vrai, et qui fonde 1e-4 : c'est le point de depart
    # recommande pour une recherche de learning rate (« searching around
    # 1e-4 »), et il est dans la bande d'Unsloth (2e-4 a 5e-6). Sur un
    # redemarrage a ~66 $ la fois, la moitie basse de la bande recommandee est
    # le bon endroit ou etre. Remonter a 2e-4 est defendable une fois le
    # correctif de dtype confirme par un run qui converge.
    learning_rate=1e-4,
    # 0.3, ET C'EST LA VALEUR DU PAPIER QLORA -- pas un chiffre invente ici.
    # Dettmers et al. 2305.14314 : max grad norm 0.3, et lora_dropout 0.05 pour
    # les modeles de 33B et 65B (0.1 en dessous de 13B). Notre 27B est du bon
    # cote de cette frontiere, et lora_dropout vaut deja 0.05 plus bas.
    #
    # IL FALLAIT SURTOUT L'ECRIRE. Non pose, `transformers` clippe a 1.0 -- le
    # defaut etait donc actif le 2026-09-04 et n'a PAS empeche la divergence.
    # Deux choses a en retenir avant de le croire suffisant :
    # les normes journalisees (76, 95) sont PRE-clip, donc elles disent que le
    # gradient etait deja monstrueux, pas que le clipping dormait ; et un
    # gradient qui contient deja un Inf produit un NaN AU clipping, que la
    # borne soit 1.0 ou 0.3. Le clipping borne l'amplitude, il ne desinfecte
    # rien : c'est divergence_guard qui arrete, pas lui.
    max_grad_norm=0.3,
    # `warmup_ratio=0.1` ici a tue le run de fumee du 2026-09-01 :
    # `SFTConfig.__init__() got an unexpected keyword argument`. transformers
    # 5.x a FONDU les deux arguments en un seul, et `warmup_steps` y est
    # desormais un `float` qui porte les deux sens (training_args.py,
    # `get_warmup_steps`) :
    #
    #     int(self.warmup_steps) if self.warmup_steps >= 1
    #     else math.ceil(num_training_steps * self.warmup_steps)
    #
    # La branche `< 1` est mot pour mot l'ancien
    # `math.ceil(num_training_steps * self.warmup_ratio)` de 4.57. Donc 0.1
    # n'est pas une approximation du reglage precedent : c'est LE MEME calcul.
    #
    # Et c'est pour ca qu'on garde le RATIO plutot que de coder un nombre de
    # pas. Un nombre de pas n'a de sens que dans un seul regime : 120 pas de
    # montee (les ~10 % d'une epoque) sur un run de 25 h, c'est vingt-quatre
    # fois `max_steps=5` en fumee -- le LR n'atteindrait jamais sa valeur de
    # croisiere et la repetition generale n'exercerait pas le meme scheduler
    # que le run reel. Le ratio suit la longueur du run, et le `ceil` garantit
    # au moins UN pas de montee meme en fumee (ceil(5 * 0.1) = 1) : c'est
    # exactement la borne qu'un int() aurait perdue.
    warmup_steps=0.1,
    lr_scheduler_type="cosine",
    logging_steps=10,
    save_strategy="steps",
    # 50, ET LE CHIFFRE SE DERIVE D'UN TEMPS, PAS D'UN NOMBRE DE PAS.
    #
    # C'etait 250. Le run reel du 2026-09-03 est mort a 7 h 18 et n'a laisse
    # AUCUN checkpoint : depot de quarantaine modifie pour la derniere fois a
    # l'instant du demarrage, trois fichiers, 0,6 Mo. La courbe etait pourtant
    # saine (4,229 -> 2,732 -> 1,522 -> 0,8416 -> 0,6916) : sept heures de
    # descente mesurees, et rien a en montrer.
    #
    # Le debit MESURE sur ce run est de ~102 s le pas sur l40sx1. A ce
    # debit, 250 pas placent le PREMIER checkpoint a ~7,1 h -- juste apres
    # l'heure ou le run est mort. Ce n'etait donc pas de la malchance : toute
    # panne survenant avant la huitieme heure emportait tout. Une revue avait
    # chiffre le risque a « ~40 % du run » et il avait ete accepte ; a 102
    # secondes le pas, 250 pas ne sont pas une granularite, c'est un pari.
    #
    # 50 pas x ~102 s = ~85 minutes de perte maximale, sous les 90 minutes
    # acceptees -- ~4 % d'un run de ~35 h. AVANT de remettre 250, lire ce que
    # ca coute : le lien entre ce nombre et le temps reel est garde par
    # tests/deploy/test_hf_job_stack_pinning.py, qui lit le debit mesure dans
    # scripts/deploy/huggingface/job_stack.json.
    save_steps=REHEARSAL_SAVE_STEPS if REHEARSAL else REAL_SAVE_STEPS,
    # RESTE A 2, et ce n'est pas un oubli. `save_total_limit` borne le disque
    # LOCAL, pas la frequence : deux dossiers, quelle que soit la cadence.
    # Monter avec `save_steps` ne protegerait rien de plus -- ce qui compte
    # est l'AGE du dernier checkpoint, pas leur nombre -- et le disque du job
    # est ephemere. Cote Hub, `hub_strategy="checkpoint"` ecrit toujours sous
    # `last-checkpoint` : l'arbre du depot ne grossit pas, seule l'HISTOIRE
    # git gagne un commit par poussee (~25 au lieu de ~5 sur une epoque). La
    # taille d'un checkpoint LoRA n'a pas ete mesuree -- voir le rapport.
    save_total_limit=2,
    # La fumee EVALUE, elle aussi. C'est la repetition generale du run de 25 h :
    # sauter l'evaluation, c'etait sauter exactement l'etape qui deborde, donc
    # rendre la repetition incapable d'attraper la panne qu'elle existe pour
    # attraper. `eval_steps` descend a la portee de `max_steps=5` en fumee,
    # sinon aucune evaluation ne se declencherait avant la fin du run.
    eval_strategy="steps",
    # En repetition, l'evaluation est DEPERIODISEE, pas coupee : son
    # mecanisme reste le meme, mais sa periode passe au-dela de
    # `max_steps` pour qu'elle ne se declenche pas. La faire tourner ici
    # sur le jeu retenu REEL (~788 exemples, ~8 min extrapolees des
    # 3,657 s pour 6 exemples de la fumee) noierait la mesure de la
    # poussee dans une mesure qui n'est pas la sienne. La fumee, elle,
    # evalue bien -- au pas 5.
    eval_steps=5 if SMOKE else (REHEARSAL_MAX_STEPS + 1 if REHEARSAL else 250),
    bf16=True,
    # AUCUN REPORTER, ET DIT EXPLICITEMENT.
    #
    # C'etait `report_to="trackio"` + `project="animetix-expert"`. Le run reel
    # du 2026-09-03 est mort a 7 h 18 dedans :
    #
    #     trackio/deploy.py::sync -> sqlite_storage.py::export_for_static_space
    #     -> _write_parquet_rows
    #     pyarrow.lib.ArrowNotImplementedError: Cannot write struct type
    #     'rank_pattern' with no child field to Parquet.
    #
    # trackio synchronise PERIODIQUEMENT vers un espace statique et serialise
    # la config du run en Parquet. La LoraConfig de PEFT porte `rank_pattern`,
    # un dict VIDE : pyarrow ne sait pas ecrire une structure sans champ. Ni
    # la donnee ni le chemin ne nous appartiennent, et le chemin tue un run de
    # 35 h a sa septieme heure. Les metriques sont deja dans les logs du job --
    # c'est de la qu'a ete lue la courbe de perte de ce run-la.
    #
    # "none" plutot que rien : sur transformers 4.x un `report_to` absent vaut
    # None, que `__post_init__` change en "all" -- donc toute integration
    # presente dans l'image se rebranche seule. Le defaut change en v5, mais
    # s'en remettre a un defaut qui vient de changer de sens entre deux
    # majeures est precisement ce que l'epinglage strict existe pour eviter.
    # Garde : tests/deploy/test_hf_job_stack_pinning.py.
    report_to="none",
    run_name="qwen38-27b-otaku-sft"
    + ("-smoke" if SMOKE else "")
    + ("-rehearsal" if REHEARSAL else ""),
    # In current TRL these belong to the CONFIG, not to the trainer: passing
    # model_init_kwargs= to SFTTrainer raises TypeError.
    # Decides plus haut, sur la config du depot : sur un checkpoint deja
    # quantifie il n'y a PAS de `quantization_config` la-dedans, parce que
    # `from_pretrained` l'ignorerait (voir le point 1 du docstring).
    model_init_kwargs=model_init_kwargs,
)

peft_config = LoraConfig(
    r=16,
    lora_alpha=32,
    lora_dropout=0.05,
    bias="none",
    task_type="CAUSAL_LM",
    # Language tower only -- the vision blocks use fused qkv/proj/linear_fc names
    # and are deliberately not matched here.
    target_modules=[
        "q_proj",
        "k_proj",
        "v_proj",
        "o_proj",
        "gate_proj",
        "up_proj",
        "down_proj",
    ],
)

trainer = SFTTrainer(
    model=TRAIN_BASE_MODEL,
    train_dataset=train_dataset,
    # INCONDITIONNEL : `None if SMOKE` privait la repetition generale du seul
    # pas qui explose (voir per_device_eval_batch_size dans SFTConfig).
    eval_dataset=eval_dataset,
    peft_config=peft_config,
    args=config,
)

# CE QUE LE MODELE PORTE VRAIMENT, une fois charge -- et avant la premiere
# seconde de GPU utile. La correction posee plus haut agit sur une config ;
# ceci lit l'attribut `compute_dtype` des modules 4-bit REELLEMENT construits,
# qui est ce qui decide du dtype des matmuls. Entre les deux il y a
# `merge_quantization_configs`, TRL, et deux majeures de transformers : assez
# de chemin pour qu'une correction se perde en silence.
#
# Le 2026-09-04, cet ecart a coute 36 h 50 et ~66 $ sans un mot dans le log.
mismatch = compute_dtype_mismatch(trainer.model)
if mismatch is not None:
    raise SystemExit(
        "DTYPE DE CALCUL INCOHERENT -- le job s'arrete avant d'entrainer.\n"
        f"  {mismatch}\n"
        "  Verifier force_compute_dtype et le passage de `config=` dans "
        "model_init_kwargs."
    )
print(
    f"Dtype de calcul verifie sur les modules charges : "
    f"{quantized_compute_dtypes(trainer.model)}"
)

# La sonde de repetition, et SEULEMENT en repetition : elle chronometre
# chaque sauvegarde et pese chaque checkpoint. En run reel elle n'existe
# pas -- on ne met pas d'instrument neuf dans un chemin de 35 h pour le
# confort du log.
rehearsal_records = []
if REHEARSAL:
    trainer.add_callback(build_probe(config.output_dir, rehearsal_records))

# INCONDITIONNEL, lui -- fumee, repetition et run reel. Il ne coute rien par
# pas (il relit ce que `transformers` journalise deja) et le seul run ou il
# aurait ete inutile est celui qui n'a pas encore diverge.
trainer.add_callback(build_divergence_guard())

try:
    trainer.train()
except DivergenceAbort as abort:
    # ON SORT ICI, ET SURTOUT PAS PLUS BAS. Tout ce qui suit
    # -- save_model(), la carte, la conversion -- PUBLIE. Au moment ou le
    # garde leve, les poids ne sont pas forcement NaN : ils explosent. Un
    # adaptateur seulement degrade traverserait check_adapter_sane en vert.
    print(abort)
    # Drainer la poussee en cours AVANT de mourir. Avec
    # `hub_always_push=True`, `_push_from_checkpoint` tourne dans un thread :
    # tuer le processus pendant qu'il televerse laisse `last-checkpoint`
    # a moitie ecrit, c'est-a-dire exactement l'artefact dont on a besoin
    # pour reprendre. `getattr` parce que c'est une API PRIVEE de
    # `transformers` : si elle disparait en v6, on veut perdre le drainage,
    # pas l'arret.
    finish_push = getattr(trainer, "_finish_current_push", None)
    if callable(finish_push):
        print("Attente de la poussee de checkpoint en cours...")
        finish_push()
    # `from None` : le rapport de divergence vient d'etre imprime en entier
    # juste au-dessus. Rechainer l'exception ajouterait une trace de pile qui
    # noierait le seul message qu'on veut voir dans le log d'un job paye.
    raise SystemExit(1) from None

# --- QUEUE DE PUBLICATION ---------------------------------------------------
# Tout ce qui suit ne s'execute que si l'entrainement s'est termine SANS
# divergence : le rattrapage ci-dessus sort en SystemExit(1) avant d'y arriver.
#
# Ce marqueur est explicite parce qu'il est LU : tests/mlops/
# test_train_otaku_qwen38.py execute cette queue sous doublures et decoupe le
# script dessus. Il decoupait sur `trainer.train()`, ce qui a cesse d'etre
# possible le 2026-09-06 -- l'appel est desormais enveloppe d'un try/except, et
# le texte qui le suit n'est plus une suite Python autonome. Deplacer ce
# commentaire, c'est deplacer ce que ces tests executent.

# INCONDITIONNEL, et avant toute publication. Deux pannes distinctes :
# - en fumee, `max_steps=5` avec `save_steps=50` ne declenche AUCUN
#   checkpoint : sans cette ligne, `output_dir` reste vide et la conversion
#   GGUF du probe echoue apres le pull de 18 Go et les 22,4 Go du checkpoint ;
# - sur le run reel, si la publication explicite de la fin echoue (401), 25 h
#   payees ne survivraient que dans le dernier checkpoint, a 50 pas.
# Hors fumee, cet appel PUBLIE aussi -- vers la QUARANTAINE
# (`_internal_call=False` avec `push_to_hub=True`). C'est voulu : ce qui part
# avant le verdict va dans un depot dont rien n'est promis.
trainer.save_model()
print(f"Adaptateur ecrit dans {config.output_dir}")

# REPOSER LA CARTE, tout de suite, avant meme le verdict.
# `Trainer.push_to_hub()` -- que `save_model()` vient d'appeler -- passe par
# `create_model_card()`, qui ECRASE `README.md` dans `output_dir`
# (`open(model_card_filepath, "w")`, transformers/trainer.py) avant d'envoyer
# le dossier. Sans cette ligne, la carte de quarantaine posee avant
# l'entrainement vient d'etre remplacee par la carte generique de TRL, et le
# depot a cesse de se denoncer -- en silence, et precisement sur les chemins
# d'echec qui sortent en SystemExit quelques lignes plus bas.
if not SMOKE:
    publish_quarantine_readme(hf_api, HUB_MODEL_ID, QUARANTINE_REPO)

# Garde de sante AVANT toute publication. Un pas d'entrainement divergent
# produit un adaptateur qui se convertit et se charge sans la moindre erreur
# (convert_lora_to_gguf.py, ollama create, ollama run sortent tous en code 0)
# et genere du charabia -- c'est ce qui s'est passe le 2026-08-26 avec un
# adaptateur public (8 tenseurs NaN, couche 7, attention). La chaine en aval
# est entierement silencieuse : sans ce garde ICI, un adaptateur divergent
# atteindrait le Hub, serait converti, bake dans l'image, et accuserait Ollama
# ou la quantification a sa place.
# Import FRERE, pas "scripts.training.check_adapter_sane" : ce script est
# lance en execution DIRECTE (`uv run scripts/training/train_otaku_qwen38.py`,
# voir le docstring). En execution directe, sys.path[0] est le repertoire du
# script lui-meme (scripts/training), pas la racine du depot -- et il
# n'existe ni scripts/__init__.py ni scripts/training/__init__.py. La forme
# scripts.training.check_adapter_sane leve ModuleNotFoundError dans CE
# scenario precis : apres save_model(), avant push_to_hub(), sur un run reel
# deja paye 25 h. La forme frere fonctionne parce que les deux fichiers sont
# dans le meme repertoire, deja sur sys.path[0].
from check_adapter_sane import format_report, scan_adapter  # noqa: E402

sanity = scan_adapter(config.output_dir)
# Le rapport COMPLET, succes comme echec. Le script ne lisait que
# `sanity["sane"]` : les tenseurs nommes, leurs comptes de valeurs et les
# avertissements (tenseurs entierement nuls) mouraient dans le seul chemin qui
# compte -- le log d'un run paye 25 h, souvent la seule trace qui survit a la
# machine louee.
# `trained=True` : ici, l'adaptateur SORT d'un entrainement. La distinction
# n'est pas cosmetique. PEFT initialise `lora_B` a zero par construction, donc
# des `lora_B` nuls sont l'etat NORMAL d'un adaptateur fraichement initialise
# -- mais apres entrainement, TOUS les `lora_B` nuls signifient que rien n'a
# ete appris : B x A vaut zero partout et la sortie est exactement celle de la
# base. Un tel adaptateur se convertit, se charge et repond ; la barriere
# d'evaluation le verrait simplement identique au stock, et rien d'autre en
# aval ne le nommerait.
print(format_report(sanity, trained=True))
if not sanity["sane"]:
    bad = ", ".join(
        name for name, _count, _total in sanity["nan_tensors"] + sanity["inf_tensors"]
    )
    raise SystemExit(
        f"Adaptateur divergent : NaN/Inf dans {bad}. "
        f"La chaine s'arrete ici : {HUB_MODEL_ID} n'est PAS atteint. Le "
        f"checkpoint reste en quarantaine ({QUARANTINE_REPO}) pour "
        "diagnostic -- voir scripts/training/check_adapter_sane.py."
    )
if sanity["all_lora_b_zero"]:
    raise SystemExit(
        f"Adaptateur inerte : les {sanity['lora_b_count']} lora_B sont "
        "entierement nuls apres entrainement -- rien n'a ete appris. "
        f"La chaine s'arrete ici : {HUB_MODEL_ID} n'est PAS atteint, le "
        f"checkpoint reste en quarantaine ({QUARANTINE_REPO}). Relire le "
        "rapport ci-dessus, puis la config LoRA (target_modules, "
        "learning_rate, gradient checkpointing)."
    )

if not SMOKE:
    # Derniere poussee vers la QUARANTAINE, apres le garde. Le depot canonique
    # n'est PAS ecrit ici et ne peut pas l'etre : `hub_model_id` est la
    # quarantaine (voir SFTConfig). La promotion vers HUB_MODEL_ID appartient a
    # scripts/training/export_otaku_adapter.sh, apres le GO de la barriere.
    print(f"Pushing adapter to {QUARANTINE_REPO} (quarantaine)...")
    trainer.push_to_hub()
    # ET ON REPOSE LA CARTE : ce push vient, lui aussi, de passer par
    # `create_model_card()`. C'est le dernier ecrasement possible, donc le
    # dernier endroit ou la reposer.
    publish_quarantine_readme(hf_api, HUB_MODEL_ID, QUARANTINE_REPO)

if REHEARSAL:
    # APRES la derniere poussee : lire le depot plus tot le jugerait a
    # moitie ecrit. `list_repo_files` est une LECTURE, elle ne modifie
    # rien dans la quarantaine.
    print(
        format_rehearsal_report(
            records=rehearsal_records,
            repo_files=hf_api.list_repo_files(QUARANTINE_REPO, repo_type="model"),
            quarantine_repo=QUARANTINE_REPO,
            real_save_steps=REAL_SAVE_STEPS,
        )
    )
    raise SystemExit(0)

print(
    f"Done. Adaptateur en QUARANTAINE : {QUARANTINE_REPO} -- non valide.\n"
    f"  Promotion vers {HUB_MODEL_ID} : uniquement apres un GO de\n"
    "  scripts/training/export_otaku_adapter.sh."
)
