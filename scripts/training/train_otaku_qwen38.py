#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = [
#     "trl>=0.12.0",
#     "peft>=0.7.0",
#     "transformers>=4.57.0",
#     "accelerate>=0.24.0",
#     "datasets",
#     "trackio",
#     "bitsandbytes",
#     "torch",
# ]
# ///
"""QLoRA SFT of the Otaku expert adapter on Qwen3.8-27B, on a rented GPU box.

Launch it directly on the rented machine (no HF Jobs orchestration for this
run -- the box is already provisioned and billed by the hour). Use `uv run`,
NOT a bare `python`: the dependencies above live in a PEP 723 `# /// script`
block, which only uv honours. A bare `python` on a fresh rented box dies in
`ModuleNotFoundError: torch` -- after the probe has already pulled 18 GB.

    HF_TOKEN=... SMOKE=1 uv run scripts/training/train_otaku_qwen38.py   # fumee
    HF_TOKEN=... uv run scripts/training/train_otaku_qwen38.py           # reel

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

CE QUE LA BARRIERE NE PROTEGE PAS -- a lire avant de faire confiance au Hub.
La publication de la fin de ce script envoie l'adaptateur PEFT vers
MissawB/otaku-qwen38-27b-adapter. Elle est protegee par le garde de sante
(NaN/Inf, adaptateur inerte), qui tourne juste avant -- mais PAS par la
barriere d'evaluation : celle-ci ne tourne qu'ensuite, sur la machine louee,
et c'est elle seule qui mesure le COMPORTEMENT (corruption, exactitude,
divergence d'avec le stock). Elle commande le `hf upload` du GGUF et le tag
servi (scripts/training/export_otaku_adapter.sh), pas ce push-ci.

Autrement dit : « rien n'est publie avant le GO » est vrai du GGUF et du tag,
FAUX de l'adaptateur PEFT. Le depot HF peut donc contenir, dans le meme
depot, un adaptateur qu'aucune barriere comportementale n'a valide. Ce projet
a deja laisse un adaptateur corrompu publie pendant des mois : ne pas lire
MissawB/otaku-qwen38-27b-adapter comme un artefact valide tant que la
barriere n'a pas rendu GO, et le retirer si elle rend NO-GO.

"""

import json
import os

import torch
import trackio
from datasets import load_dataset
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
HUB_MODEL_ID = os.getenv("HUB_MODEL_ID", "MissawB/otaku-qwen38-27b-adapter")
# A smoke run proves the model loads, the collator accepts our text-only
# samples and a step runs -- before committing to the 25h real run. On a
# rented-by-the-hour box the hour is paid either way; what SMOKE buys is not
# money, it is catching a load/collator/config failure before those 25h start.
SMOKE = os.getenv("SMOKE", "").strip().lower() in ("1", "true", "yes")

# Import FRERE (voir la note detaillee sur check_adapter_sane en fin de
# fichier : ce script tourne en execution directe, sys.path[0] est
# scripts/training et il n'existe aucun __init__.py).
#
# Le jeu retenu est le PREMIER element de la barriere d'evaluation (spec §2).
# Son nom, sa taille minimale et le nom de son producteur vivent dans
# held_out.py, importe AUSSI par evaluate_otaku_adapter.py : une seule source,
# pas deux constantes qu'un garde regex doit maintenir egales.
from base_quantization import build_model_init_kwargs  # noqa: E402
from held_out import held_out_path, refuse_to_clobber  # noqa: E402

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
model_init_kwargs = build_model_init_kwargs(base_config, torch.bfloat16)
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

config = SFTConfig(
    output_dir="otaku-qwen38-27b-adapter",
    # JAMAIS de publication automatique. `transformers` publie a DEUX endroits
    # quand `push_to_hub` est vrai, tous deux AVANT le garde de sante :
    #   - a chaque checkpoint (`_push_from_checkpoint`, saute uniquement en
    #     hub_strategy END) : pas 250, 500, 750, soit des heures avant la fin ;
    #   - dans `Trainer.save_model()` appele par l'utilisateur
    #     (`_internal_call=False` -> `push_to_hub("Model save")`) -- et ce
    #     script appelle `save_model()` JUSTE AVANT le garde.
    # Avec `push_to_hub=True`, le commentaire du garde plus bas etait donc faux :
    # un adaptateur divergent atteignait le Hub quand meme. La publication est
    # desormais un appel EXPLICITE, apres le verdict (voir la fin du fichier).
    push_to_hub=False,
    hub_model_id=HUB_MODEL_ID,
    hub_token=HF_TOKEN,
    # Sans effet tant que push_to_hub reste faux : garde de defense en
    # profondeur si quelqu'un le rallume un jour.
    hub_strategy="end",
    num_train_epochs=1,
    max_steps=5 if SMOKE else -1,
    # 27B en 4-bit sur A100 40 Go : le lot par device descend, l'accumulation
    # monte pour garder un lot effectif de 32.
    per_device_train_batch_size=1,
    # EXPLICITE, et egal au lot d'entrainement. Non pose, il retombe au defaut
    # de `transformers` : 8. Le lot d'entrainement est a 1 parce que la memoire
    # est tendue ; laisser celui d'evaluation a 8 fait deborder le SEUL chemin
    # qui materialise les logits de tout le lot d'un coup -- a max_length=4096
    # sur un vocabulaire de 152 k, un lot de 8 pese ~10 Go une fois upcaste en
    # fp32 par la loss. Et `transformers` EVALUE AVANT DE SAUVEGARDER : avec
    # eval_steps et save_steps tous deux a 250, l'OOM tombe vers l'heure 5,
    # AVANT le premier checkpoint. Cinq heures payees, zero artefact.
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
    learning_rate=2e-4,
    warmup_ratio=0.1,
    lr_scheduler_type="cosine",
    logging_steps=10,
    save_strategy="steps",
    save_steps=250,
    save_total_limit=2,
    # La fumee EVALUE, elle aussi. C'est la repetition generale du run de 25 h :
    # sauter l'evaluation, c'etait sauter exactement l'etape qui deborde, donc
    # rendre la repetition incapable d'attraper la panne qu'elle existe pour
    # attraper. `eval_steps` descend a la portee de `max_steps=5` en fumee,
    # sinon aucune evaluation ne se declencherait avant la fin du run.
    eval_strategy="steps",
    eval_steps=5 if SMOKE else 250,
    bf16=True,
    report_to="trackio",
    project="animetix-expert",
    run_name="qwen38-27b-otaku-sft" + ("-smoke" if SMOKE else ""),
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

trainer.train()

# INCONDITIONNEL, et avant toute publication. Deux pannes distinctes :
# - en fumee, `max_steps=5` avec `save_steps=250` ne declenche AUCUN
#   checkpoint : sans cette ligne, `output_dir` reste vide et la conversion
#   GGUF du probe echoue apres le pull de 18 Go et les 22,4 Go du checkpoint ;
# - sur le run reel, si la publication explicite de la fin echoue (401), 25 h
#   payees ne survivraient que dans le dernier checkpoint a 250 pas.
# `save_model()` n'ecrit QUE sur disque : `push_to_hub` est faux dans la
# config, precisement pour que cet appel-ci ne publie rien (voir SFTConfig).
trainer.save_model()
print(f"Adaptateur ecrit dans {config.output_dir}")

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
        "Publication refusee -- voir scripts/training/check_adapter_sane.py."
    )
if sanity["all_lora_b_zero"]:
    raise SystemExit(
        f"Adaptateur inerte : les {sanity['lora_b_count']} lora_B sont "
        "entierement nuls apres entrainement -- rien n'a ete appris. "
        "Publication refusee ; relire le rapport ci-dessus, puis la config "
        "LoRA (target_modules, learning_rate, gradient checkpointing)."
    )

if not SMOKE:
    # La SEULE publication du script, et elle est ici : apres le garde, jamais
    # avant. `Trainer.push_to_hub()` fonctionne malgre `push_to_hub=False` dans
    # la config -- il appelle `init_hf_repo(token=self.args.hub_token)` lui-meme
    # quand le depot n'a pas ete initialise (transformers/trainer.py,
    # « In case the user calls this method with args.push_to_hub = False »).
    print(f"Pushing adapter to {HUB_MODEL_ID}...")
    trainer.push_to_hub()

trackio.finish()
print("Done.")
