#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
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
"""Re-mesure, sur la PILE DU JOB, les faits dont la recette Otaku depend.

POURQUOI CE FICHIER EXISTE.
Les gardes de `tests/mlops/` etablissent des faits en lisant la source
installee dans `.venv` : transformers 4.57.6, trl 0.12.1. Le job resout
transformers 5.16.1 et trl 1.12.0 -- deux sauts de version MAJEURE. Un test
vert sur le poste de developpement ne dit donc rien de l'environnement qui
paie 25 heures de GPU. C'est ainsi que `warmup_ratio` a survecu a une suite
entierement verte jusqu'a mourir dans le premier job (`SFTConfig.__init__()
got an unexpected keyword argument`).

COMMENT L'UTILISER.
Avant chaque campagne, et apres tout changement d'un pin :

    hf jobs uv run --flavor cpu-basic --secrets HF_TOKEN \\
        scripts/deploy/huggingface/verify_job_stack.py

C'est un job CPU de quelques minutes : il ne charge aucun poids, ne
telecharge aucun modele, n'ecrit rien sur le Hub. Il resout la pile epinglee,
imprime les versions REELLEMENT resolues, et sort non nul au premier ecart.
Le verdict se reporte ensuite dans `job_stack.json`, que
`tests/deploy/test_hf_job_stack_pinning.py` confronte a ce fichier.

CE FICHIER EST EN ASCII PUR, comme `hf_job_entrypoint.py` et pour la meme
raison : `hf jobs uv run` lit le script avec `open(path, "r")` sans encodage,
donc dans la locale du poste (cp1252 ici). Un accent partirait deforme.

CE QU'IL MESURE, ET CE QU'IL NE MESURE PAS.
Il mesure ce qui se lit sans GPU : les versions resolues, les arguments que
les configs ACCEPTENT, et les cinq faits porteurs dans la source de
`transformers` et de `trl`. Il ne mesure pas ce qui demande des poids -- le pic memoire
d'une evaluation, le comportement de bitsandbytes sur A100, la convergence.
Ces choses-la, seul le run de fumee les voit.
"""

import dataclasses
import importlib
import importlib.metadata
import inspect
import math
import pathlib
import sys
import types
import warnings

# La pile EXACTE que le bloc PEP 723 ci-dessus epingle. Recopiee ici parce que
# `hf jobs uv run` ne televerse QUE ce fichier : la sonde ne peut lire ni le
# manifeste, ni le point d'entree, ni quoi que ce soit du depot. Le seul
# endroit ou la copie et l'original se croisent est
# tests/deploy/test_hf_job_stack_pinning.py.
PINNED = {
    "trl": "1.12.0",
    "peft": "0.20.0",
    "transformers": "5.16.1",
    "accelerate": "1.14.0",
    "datasets": "5.0.1",
    "bitsandbytes": "0.50.2",
    "torch": "2.13.0",
    "torchvision": "0.28.0",
    "huggingface-hub": "1.29.0",
    "safetensors": "0.8.0",
}

# La valeur que la recette passe a `warmup_steps`, recopiee ici parce que la
# sonde ne peut pas lire le depot. C'est le SEUL argument dont la recette
# depend d'une SEMANTIQUE et pas seulement d'une existence : 0.1 doit vouloir
# dire "10 % du parcours", pas "0.1 pas". Le lien avec la recette est tenu
# par tests/deploy/test_hf_job_stack_pinning.py.
WARMUP_STEPS = 0.1

# Les cinq faits porteurs. `evidence` porte des EXTRAITS de source, pas des
# resumes : un resume ne se re-cherche pas, un extrait si. C'est la difference
# entre un fait mesure et un fait raconte.
FACTS = {
    "the_processor_permission_comes_only_from_the_config": {
        # Le seul fait porteur qui vienne de `trl` et non de `transformers`.
        # trl 1.12.0 lit `trust_remote_code` a DEUX endroits qui ne se valent
        # pas : `setdefault` laisse gagner ce que `model_init_kwargs` porte
        # deja (donc le True de base_quantization.build_model_init_kwargs)
        # pour les POIDS, tandis que le processeur ne lit que
        # `args.trust_remote_code` -- False par defaut. Sans
        # `trust_remote_code=True` dans SFTConfig, la recette demanderait du
        # code distant pour le modele et le refuserait pour le tokenizer.
        # Si `setdefault` devenait une affectation seche, ou si le processeur
        # se mettait a lire model_init_kwargs, la ligne de la recette
        # changerait de sens : c'est pour ca que ce fait se re-mesure.
        "module": "trl.trainer.sft_trainer",
        "evidence": [
            'model_init_kwargs.setdefault("trust_remote_code", args.trust_remote_code)',
            "get_config_model_id(model.config), trust_remote_code=args.trust_remote_code",
        ],
    },
    "a_passed_bnb_config_is_ignored": {
        "module": "transformers.quantizers.auto",
        "evidence": [
            "already has a `quantization_config` attribute",
            "LOADING_ATTRIBUTES_CONFIG_TYPES",
        ],
    },
    "save_model_publishes_when_push_to_hub_is_set": {
        "module": "transformers.trainer",
        "evidence": ["if self.args.push_to_hub and not _internal_call:"],
    },
    "checkpoint_pushes_exclude_the_checkpoint_directory": {
        "module": "transformers.trainer",
        "evidence": [
            'ignore_patterns=["_*", f"{PREFIX_CHECKPOINT_DIR}-*"]',
            "if not self.args.hub_always_push and self.push_in_progress is not None",
        ],
    },
    "evaluation_runs_before_saving": {
        "module": "transformers.trainer",
        "evidence": [
            "if self.control.should_evaluate:",
            "if self.control.should_save:",
        ],
    },
}

# Tout ce que la recette et le point d'entree passent par mot-cle. La liste
# est confrontee a l'AST des scripts par
# tests/deploy/test_hf_job_stack_pinning.py : elle ne peut donc pas prendre du
# retard sur la recette sans faire rougir la suite locale.
CALL_SITES = {
    "trl:SFTConfig": [
        "output_dir",
        "trust_remote_code",
        "push_to_hub",
        "hub_model_id",
        "hub_token",
        "hub_strategy",
        "hub_always_push",
        "num_train_epochs",
        "max_steps",
        "per_device_train_batch_size",
        "per_device_eval_batch_size",
        "gradient_accumulation_steps",
        "max_length",
        "gradient_checkpointing",
        "learning_rate",
        "max_grad_norm",
        "warmup_steps",
        "lr_scheduler_type",
        "logging_steps",
        "save_strategy",
        "save_steps",
        "save_total_limit",
        "eval_strategy",
        "eval_steps",
        "bf16",
        "report_to",
        "run_name",
        "model_init_kwargs",
    ],
    "peft:LoraConfig": [
        "r",
        "lora_alpha",
        "lora_dropout",
        "bias",
        "task_type",
        "target_modules",
    ],
    "trl:SFTTrainer": [
        "model",
        "train_dataset",
        "eval_dataset",
        "peft_config",
        "args",
    ],
    "transformers:BitsAndBytesConfig": [
        "load_in_4bit",
        "bnb_4bit_quant_type",
        "bnb_4bit_use_double_quant",
        "bnb_4bit_compute_dtype",
    ],
    "datasets:load_dataset": ["split"],
    "datasets:Dataset.map": ["remove_columns"],
    "datasets:Dataset.train_test_split": ["test_size", "seed"],
    "transformers:AutoConfig.from_pretrained": ["trust_remote_code", "token"],
    "huggingface_hub:HfApi": ["token"],
    "huggingface_hub:HfApi.create_repo": ["repo_type", "private", "exist_ok"],
    "huggingface_hub:HfApi.upload_file": [
        "path_or_fileobj",
        "path_in_repo",
        "repo_id",
        "repo_type",
        "commit_message",
    ],
    "huggingface_hub:snapshot_download": [
        "repo_id",
        "repo_type",
        "revision",
        "token",
        "allow_patterns",
    ],
}


class Drift(Exception):
    """Un ecart entre ce qui a ete mesure et ce que la pile fait maintenant."""


def check_versions() -> list:
    """Les versions REELLEMENT resolues valent-elles les versions epinglees ?

    `uv` peut resoudre autre chose qu'un pin exact -- une contrainte
    transitive, une roue substituee, un pin qu'on a bouge en oubliant ce
    fichier. On lit ce qui est INSTALLE, pas ce qui est demande.
    """
    problems = []
    for name, expected in sorted(PINNED.items()):
        try:
            found = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            problems.append(f"{name} : absent de l'environnement du job")
            continue
        status = "ok" if found == expected else "ECART"
        print(f"  {name:<20} attendu {expected:<10} resolu {found:<10} {status}")
        if found != expected:
            problems.append(f"{name} : epingle {expected}, resolu {found}")
    return problems


def check_facts() -> list:
    """Chaque extrait enregistre se retrouve-t-il dans la source installee ?"""
    problems = []
    for key, fact in sorted(FACTS.items()):
        module = importlib.import_module(fact["module"])
        source = pathlib.Path(module.__file__).read_text(
            encoding="utf-8", errors="replace"
        )
        missing = [snippet for snippet in fact["evidence"] if snippet not in source]
        print(f"  {key:<52} {'ok' if not missing else 'ECART'}")
        for snippet in missing:
            problems.append(
                f"{key} : extrait absent de {fact['module']} -- {snippet!r}"
            )
    return problems


def check_evaluation_precedes_saving() -> list:
    """L'ORDRE, que la seule presence des deux extraits ne prouve pas.

    C'est lui qui fait qu'un debordement d'evaluation tombe AVANT le premier
    checkpoint -- donc que des heures payees ne laissent aucun artefact. La
    recette en tire `per_device_eval_batch_size=1`.
    """
    from transformers import trainer as trainer_module

    body = inspect.getsource(trainer_module.Trainer._maybe_log_save_evaluate)
    evaluate = body.find("if self.control.should_evaluate:")
    save = body.find("if self.control.should_save:")
    ok = 0 <= evaluate < save
    print(f"  evaluation avant sauvegarde{'':<26} {'ok' if ok else 'ECART'}")
    if not ok:
        return [
            "_maybe_log_save_evaluate n'evalue plus avant de sauvegarder "
            f"(evaluate={evaluate}, save={save}) : relire le choix de "
            "per_device_eval_batch_size dans la recette."
        ]
    return []


def check_a_passed_bnb_config_is_really_ignored() -> list:
    """Le fait EXECUTE, pas seulement lu.

    On appelle ce que `from_pretrained` appelle, avec un config de checkpoint
    et un config d'appel volontairement differents. Si transformers se mettait
    a honorer celui qu'on passe, `base_quantization.py` perdrait sa raison
    d'etre -- et la recette decrirait une quantification appliquee alors
    qu'elle croit le contraire.
    """
    from transformers import BitsAndBytesConfig
    from transformers.quantizers.auto import AutoHfQuantizer

    from_checkpoint = {
        "quant_method": "bitsandbytes",
        "load_in_4bit": True,
        "load_in_8bit": False,
        "bnb_4bit_quant_type": "nf4",
        "bnb_4bit_use_double_quant": True,
        "bnb_4bit_compute_dtype": "bfloat16",
    }
    ours = BitsAndBytesConfig(
        load_in_4bit=True,
        bnb_4bit_quant_type="fp4",
        bnb_4bit_use_double_quant=False,
    )
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        merged = AutoHfQuantizer.merge_quantization_configs(from_checkpoint, ours)

    problems = []
    if merged.bnb_4bit_quant_type != "nf4":
        problems.append(
            "transformers HONORE desormais le quant_type passe a "
            f"from_pretrained ({merged.bnb_4bit_quant_type!r}) : la decision de "
            "scripts/training/base_quantization.py doit etre relue."
        )
    if merged.bnb_4bit_use_double_quant is not True:
        problems.append("bnb_4bit_use_double_quant a ete repris du config passe")
    if not any("already has a `quantization_config`" in str(w.message) for w in caught):
        problems.append(
            "aucun avertissement emis : l'ecrasement serait devenu totalement "
            "muet, ou le mecanisme a change"
        )
    print(f"  bnb config passe ignore{'':<30} {'ok' if not problems else 'ECART'}")
    return problems


def check_a_corrected_checkpoint_config_survives_the_merge() -> list:
    """LE maillon du correctif du 2026-09-06, execute plutot que raisonne.

    Le checkpoint `unsloth/Qwen3.8-27B-unsloth-bnb-4bit` annonce
    `bnb_4bit_compute_dtype: float16` alors que la recette entraine en bf16 :
    les matmuls quantifies tournaient en fp16, sans GradScaler (c'est un
    mecanisme fp16, que `bf16=True` n'active pas), et fp16 deborde a 65504.
    36 h 50 de L40S, 1207 pas, un adaptateur entierement NaN.

    On ne peut PAS corriger en passant une autre config -- c'est ce que le
    check precedent mesure. `base_quantization.force_compute_dtype` corrige
    donc CELLE DU CHECKPOINT, en place. Ce check verifie que la correction
    survit a la conversion que `merge_quantization_configs` fait du dict, sur
    la pile REELLE : `bnb_4bit_compute_dtype` y arrive sous forme de CHAINE,
    et rien ne garantit d'avance qu'une chaine soit acceptee la ou la recette
    passe d'ordinaire un `torch.dtype`.

    Le garde vivant reste `compute_dtype_mismatch`, qui lit les modules
    charges dans le job. Celui-ci coute quelques centimes et tombe avant toute
    allocation de GPU.
    """
    import torch
    from transformers.quantizers.auto import AutoHfQuantizer

    corrected = {
        "quant_method": "bitsandbytes",
        "load_in_4bit": True,
        "load_in_8bit": False,
        "bnb_4bit_quant_type": "nf4",
        "bnb_4bit_use_double_quant": True,
        # La correction, sous la forme EXACTE que force_compute_dtype ecrit :
        # une chaine, parce qu'a ce stade `quantization_config` n'est encore
        # que le dict issu du config.json.
        "bnb_4bit_compute_dtype": "bfloat16",
    }
    problems = []
    try:
        merged = AutoHfQuantizer.merge_quantization_configs(corrected, None)
    except Exception as error:  # noqa: BLE001 -- rapporte, pas propage
        print(f"  dtype corrige survit au merge{'':<24} ECART")
        return [
            "merge_quantization_configs a refuse un `bnb_4bit_compute_dtype` "
            f"donne en chaine ({type(error).__name__}: {error}). La correction "
            "de scripts/training/base_quantization.py ne peut pas fonctionner "
            "sous cette forme."
        ]

    measured = getattr(merged, "bnb_4bit_compute_dtype", None)
    if measured is not torch.bfloat16:
        problems.append(
            f"le dtype de calcul corrige ne ressort pas en bfloat16 mais "
            f"{measured!r}. C'est exactement l'ecart qui a coute 36 h 50 de "
            "L40S le 2026-09-04 -- fp16 dans les matmuls quantifies, bf16 "
            "partout ailleurs, aucun GradScaler."
        )
    # DISCRIMINATION : si le merge rendait bfloat16 quoi qu'on lui donne, le
    # controle ci-dessus serait vert sans rien mesurer.
    unchanged = dict(corrected, bnb_4bit_compute_dtype="float16")
    control = AutoHfQuantizer.merge_quantization_configs(unchanged, None)
    if getattr(control, "bnb_4bit_compute_dtype", None) is not torch.float16:
        problems.append(
            "le temoin ne ressort pas en float16 : merge_quantization_configs "
            "ne lit plus `bnb_4bit_compute_dtype` du dict, et ce check ne "
            "mesure donc rien."
        )
    print(
        f"  dtype corrige survit au merge{'':<24} {'ok' if not problems else 'ECART'}"
    )
    return problems


def check_warmup_steps_still_means_a_ratio_below_one() -> list:
    """La SEMANTIQUE de `warmup_steps`, executee -- pas lue.

    `check_call_sites` prouve que l'argument EXISTE. Il ne prouve pas qu'il
    veuille encore dire la meme chose. transformers 5.x a fondu
    `warmup_ratio` dans `warmup_steps`, desormais un float dont une valeur
    < 1 est un RATIO ; la recette y passe 0.1 pour "10 % du parcours". Si
    cette branche disparaissait, `0.1` retomberait sur `int(0.1) == 0` :
    aucune montee de LR, aucune erreur, aucun mot dans le log. Une
    degradation muette sur 25 h de GPU -- exactement le genre de panne qu'un
    argument accepte mais reinterprete produit.

    On appelle la methode avec un objet minimal plutot que de construire un
    vrai `TrainingArguments` : `__post_init__` monte accelerate et sonde le
    materiel, ce qui n'a rien a faire dans une sonde qui doit rester a
    quelques centimes. Si la methode se met a lire un autre attribut, le
    `AttributeError` est RAPPORTE, pas propage : une sonde qui plante ne dit
    pas laquelle des deux choses a bouge.
    """
    from transformers import TrainingArguments

    method = getattr(TrainingArguments, "get_warmup_steps", None)
    if method is None:
        print(f"  warmup_steps ratio{'':<35} INTROUVABLE")
        return [
            "TrainingArguments.get_warmup_steps a disparu : la facon dont "
            f"warmup_steps={WARMUP_STEPS} est interprete n'est plus lisible "
            "ici. Relire le reglage de montee du LR dans la recette."
        ]

    problems = []
    # Les deux regimes de la recette : max_steps=5 en fumee, ~1200 pas sur
    # une epoque du run reel. Le premier est le plus revelateur -- c'est la
    # ou un int() ferait tomber la montee a zero.
    for total in (5, 1200):
        expected = math.ceil(total * WARMUP_STEPS)
        try:
            measured = method(types.SimpleNamespace(warmup_steps=WARMUP_STEPS), total)
        except Exception as error:  # noqa: BLE001 -- rapporte, pas propage
            problems.append(
                f"get_warmup_steps a lu autre chose que warmup_steps "
                f"({type(error).__name__}: {error}). La valeur {WARMUP_STEPS} "
                "de la recette ne veut peut-etre plus dire un ratio."
            )
            break
        if measured != expected:
            problems.append(
                f"warmup_steps={WARMUP_STEPS} sur {total} pas donne "
                f"{measured} pas de montee, et non {expected}. La recette "
                "croit demander 10 % du parcours."
            )
    # La borne que le `ceil` existe pour tenir : en fumee, au moins UN pas.
    if not problems and math.ceil(5 * WARMUP_STEPS) < 1:
        problems.append(
            f"warmup_steps={WARMUP_STEPS} ne donne aucun pas de montee en "
            "fumee : la repetition generale n'exercerait pas le scheduler."
        )
    print(f"  warmup_steps vaut un ratio{'':<27} {'ok' if not problems else 'ECART'}")
    return problems


def _resolve(spec: str):
    module_name, _, attribute_path = spec.partition(":")
    target = importlib.import_module(module_name)
    for part in attribute_path.split("."):
        target = getattr(target, part)
    return target


def _accepted_names(target):
    """(noms acceptes, indecidable ?) pour `target`.

    ON LIT L'APPEL, PAS LA DECLARATION. Un controle d'acceptation d'arguments
    doit refleter ce que l'appel accepte reellement, et la seule chose qui le
    decrive est la SIGNATURE : `inspect.signature` d'une classe suit son
    `__init__` (ou son `__new__`), et pour une dataclass a `__init__` genere
    elle rend exactement les champs -- moins ceux declares `init=False`, que
    l'appel refuse alors que `dataclasses.fields()` les liste.

    CE QUE CETTE FONCTION A DEJA EU FAUX. Elle interrogeait
    `dataclasses.fields()` des que `is_dataclass` disait oui, et refusait
    donc les quatre arguments de `BitsAndBytesConfig` : cette classe est une
    dataclass DE NOM (`fields()` -> ['quant_method'] seul), ses parametres
    vivent dans un `__init__` ecrit a la main. Mesure sur transformers 5.16.1
    par job CPU le 2026-09-02 ; l'appel a quatre arguments reussit. Une
    barriere qui crie au loup finit debranchee : mieux vaut INDECIDABLE qu'un
    refus faux.

    LES CHAMPS RESTENT UTILES DANS UN SEUL CAS : quand la signature porte un
    `**kwargs`, elle ne peut plus trancher, mais un nom qui EST un champ de
    la dataclass est accepte quand meme -- le `**kwargs` route vers lui. On
    les ajoute donc la, et seulement la : sur une signature decidable, un
    champ absent de l'appel est vraiment refuse, et l'ajouter fabriquerait un
    faux negatif.
    """
    accepted = set()
    try:
        parameters = inspect.signature(target).parameters
    except (TypeError, ValueError):
        # Un callable dont Python ne sait pas rendre la signature (type natif,
        # extension C). On ne sait pas : on le DIT.
        undecidable = True
    else:
        accepted |= set(parameters)
        undecidable = any(
            parameter.kind is inspect.Parameter.VAR_KEYWORD
            for parameter in parameters.values()
        )
    if undecidable and dataclasses.is_dataclass(target):
        accepted |= {field.name for field in dataclasses.fields(target) if field.init}
    return accepted - {"self", "cls"}, undecidable


def check_call_sites() -> list:
    """Chaque argument que la recette passe existe-t-il encore ?"""
    problems = []
    for spec, arguments in sorted(CALL_SITES.items()):
        try:
            target = _resolve(spec)
        except (ImportError, AttributeError) as error:
            problems.append(f"{spec} : introuvable ({error})")
            print(f"  {spec:<52} INTROUVABLE")
            continue
        accepted, undecidable = _accepted_names(target)
        rejected = sorted(name for name in arguments if name not in accepted)
        if rejected and undecidable:
            # `**kwargs` : la signature ne PEUT PAS trancher. On le dit.
            print(f"  {spec:<52} indecidable (**kwargs) : {rejected}")
            continue
        print(f"  {spec:<52} {'ok' if not rejected else 'REFUSES ' + str(rejected)}")
        for name in rejected:
            problems.append(
                f"{spec} : l'argument {name!r} n'existe plus. La recette le "
                "passe -- le job mourrait en TypeError, apres le pull des "
                "poids de depart."
            )
    return problems


def main() -> int:
    print("=" * 72)
    print("Pile du job Otaku -- verification AVANT campagne (aucun GPU, aucun poids)")
    print(f"  python : {sys.version.split()[0]}")
    print("=" * 72)

    problems = []
    print("\n[1/4] Versions resolues")
    problems += check_versions()
    print("\n[2/4] Faits porteurs, lus dans la source installee")
    problems += check_facts()
    problems += check_evaluation_precedes_saving()
    print("\n[3/4] Faits porteurs, executes")
    problems += check_a_passed_bnb_config_is_really_ignored()
    problems += check_a_corrected_checkpoint_config_survives_the_merge()
    problems += check_warmup_steps_still_means_a_ratio_below_one()
    print("\n[4/4] Arguments que la recette passe")
    problems += check_call_sites()

    print("\n" + "=" * 72)
    if problems:
        print(f"ECART -- {len(problems)} probleme(s). NE PAS lancer la campagne :")
        for problem in problems:
            print(f"  - {problem}")
        print(
            "\nChaque ligne ci-dessus est une decision de la recette qui repose "
            "sur un fait qui n'est plus vrai, ou un argument qui n'existe plus. "
            "Relire, corriger, re-mesurer, puis reporter le verdict dans "
            "scripts/deploy/huggingface/job_stack.json."
        )
        return 1
    print("Pile conforme au manifeste. La campagne peut partir.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
