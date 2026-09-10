"""Comment quantifier, selon ce que le point de depart porte DEJA.

Source unique, importee par `train_otaku_qwen38.py` en frere (le script tourne
en execution directe, cf. son docstring) et par les tests en
`scripts.training.base_quantization`.

Le fait qui fonde ce module, MESURE sur transformers 4.57.6 et re-mesure a
chaque execution de tests/mlops/test_base_quantization.py :

    `from_pretrained` ne fusionne pas, et n'echoue pas, quand le checkpoint
    porte deja un `quantization_config` et qu'on lui en passe un autre. Il
    IGNORE celui qu'on passe.

    transformers/quantizers/auto.py, `get_hf_quantizer` :
        pre_quantized = hasattr(config, "quantization_config")
        if pre_quantized:
            config.quantization_config = AutoHfQuantizer.merge_quantization_configs(
                config.quantization_config, quantization_config)
    puis `merge_quantization_configs` :
        - meme classe des deux cotes (BitsAndBytesConfig) -> pas de ValueError ;
        - `BitsAndBytesConfig` n'est PAS dans la liste des configs dont les
          « loading attributes » sont recopies (GPTQ, AWQ, AutoRound, FbgemmFp8,
          CompressedTensors, Mxfp4) -> rien n'est repris de celui qu'on passe ;
        - `warnings.warn("... The quantization_config from the model will be
          used.")` -- un UserWarning, dans le log d'un run de 25 h.

Consequence pratique : passer un `BitsAndBytesConfig` a un checkpoint bnb-4bit
ne change rien a ce qui est charge, mais fait CROIRE le contraire a qui relit
la recette. On ne le passe donc que quand il sert -- sur un depot de poids
pleins.
"""

from transformers import BitsAndBytesConfig

# Le nom torch du dtype de calcul que la recette entraine (bf16=True dans
# SFTConfig). Ecrit une fois : c'est la valeur que le checkpoint doit annoncer
# et que les modules 4-bit doivent porter une fois charges.
TRAINING_COMPUTE_DTYPE_NAME = "bfloat16"


def is_already_quantized(base_config) -> bool:
    """Le checkpoint porte-t-il sa propre quantification ?

    On lit EXACTEMENT le fait que transformers lit lui-meme
    (`pre_quantized = hasattr(config, "quantization_config")`), et non le nom
    du depot : un depot peut s'appeler `-bnb-4bit` sans l'etre, ou l'etre sans
    le dire. La config, elle, est ce sur quoi `from_pretrained` decidera.
    """
    return hasattr(base_config, "quantization_config")


def build_model_init_kwargs(base_config, compute_dtype) -> dict:
    """Les `model_init_kwargs` de `SFTConfig` pour ce point de depart.

    Sur un checkpoint deja quantifie, la cle `quantization_config` est ABSENTE
    -- pas parce qu'elle ferait echouer le chargement (elle ne ferait rien du
    tout), mais parce qu'une recette qui la porte decrit une quantification qui
    ne sera jamais appliquee.
    """
    kwargs = {
        "dtype": compute_dtype,
        "trust_remote_code": True,
    }
    if not is_already_quantized(base_config):
        # 4-bit QLoRA a la volee : un 27B en bf16 ne tient sur aucune des
        # cartes visees.
        kwargs["quantization_config"] = BitsAndBytesConfig(
            load_in_4bit=True,
            bnb_4bit_quant_type="nf4",
            bnb_4bit_use_double_quant=True,
            bnb_4bit_compute_dtype=compute_dtype,
        )
    return kwargs


def declared_compute_dtype(base_config):
    """Le `bnb_4bit_compute_dtype` que le CHECKPOINT annonce, ou None.

    Rendu tel qu'il est ecrit dans config.json -- une chaine, pas un
    `torch.dtype` : a ce stade `quantization_config` n'est encore qu'un dict
    issu du JSON, et c'est precisement sous cette forme que
    `merge_quantization_configs` le convertira.
    """
    raw = getattr(base_config, "quantization_config", None)
    if isinstance(raw, dict):
        return raw.get("bnb_4bit_compute_dtype")
    return getattr(raw, "bnb_4bit_compute_dtype", None)


def force_compute_dtype(base_config, dtype_name=TRAINING_COMPUTE_DTYPE_NAME):
    """CORRIGER la config du checkpoint, faute de pouvoir en passer une autre.

    POURQUOI CETTE FONCTION EXISTE -- et c'est la panne du 2026-09-04.
    `unsloth/Qwen3.8-27B-unsloth-bnb-4bit` annonce `bnb_4bit_compute_dtype:
    float16` (et `torch_dtype: float16`), alors que `Qwen/Qwen3.8-27B`, le
    modele d'origine, est nativement `bfloat16` : c'est le repack 4-bit qui a
    change de dtype. La recette, elle, entraine en `bf16=True`.

    Les matmuls des couches quantifiees tournaient donc en FP16 -- le
    `bnb_4bit_compute_dtype` ne decrit que ca : « dequantifier le 4-bit, caster
    au compute_dtype, multiplier, recaster » -- pendant que tout le reste
    (parametres LoRA, que TRL force en bf16 lignes 1150-1157 de sft_trainer.py,
    normalisations, etats de l'optimiseur) etait en bf16. Et comme `bf16=True`,
    `transformers` ne monte AUCUN `GradScaler` : c'est un mecanisme fp16, et il
    n'existait donc pas pour rattraper un depassement fp16.

    Le maximum representable en fp16 est 65504. La trace du run le dit mot pour
    mot : grad_norm stable a 0.32 pendant 200 pas, puis 8.06, 76.0, 95.0, puis
    NaN au pas 320. C'est une signature de depassement, pas de learning rate --
    Unsloth recommande 2e-4 y compris a cette taille.

    ON NE PEUT PAS CORRIGER EN PASSANT UNE AUTRE CONFIG. Quand le checkpoint
    porte deja un `quantization_config`, `merge_quantization_configs` ne
    recopie RIEN de celle qu'on passe (`BitsAndBytesConfig` est absent de
    `LOADING_ATTRIBUTES_CONFIG_TYPES`) : voir le docstring du module. Le SEUL
    objet que `from_pretrained` lira est celui-ci. On le corrige donc en place,
    et on passe `config=` pour qu'il soit bien celui-la.

    Rend le nom du dtype qui etait annonce avant correction, ou None si le
    checkpoint n'est pas quantifie -- pour que l'appelant puisse DIRE ce qu'il
    a change, plutot que de le faire en silence.
    """
    if not is_already_quantized(base_config):
        return None
    before = declared_compute_dtype(base_config)
    raw = base_config.quantization_config
    if isinstance(raw, dict):
        raw["bnb_4bit_compute_dtype"] = dtype_name
    else:
        raw.bnb_4bit_compute_dtype = dtype_name
    return before


def quantized_compute_dtypes(model) -> dict:
    """Les `compute_dtype` REELLEMENT portes par les modules 4-bit charges.

    On lit les MODULES, pas la config. Une config peut etre corrigee, passee,
    puis ignoree quelque part sur le chemin -- c'est exactement ce que
    `merge_quantization_configs` fait a celle qu'on passe. Ce qui decide du
    dtype des matmuls est l'attribut `compute_dtype` que `Linear4bit` porte
    apres construction, et rien d'autre.

    Repere par la PRESENCE de l'attribut plutot que par le type, pour ne pas
    avoir a importer bitsandbytes ici : ce module doit rester importable par la
    suite de tests sans tirer la pile ML.
    """
    counts: dict = {}
    for module in model.modules():
        dtype = getattr(module, "compute_dtype", None)
        if dtype is None:
            continue
        name = str(dtype).replace("torch.", "")
        counts[name] = counts.get(name, 0) + 1
    return counts


def compute_dtype_mismatch(model, expected=TRAINING_COMPUTE_DTYPE_NAME):
    """Rend le motif du refus, ou None si les modules 4-bit sont au bon dtype.

    Ne leve pas : c'est une fonction de decision, testable sans GPU. Deux
    ecarts distincts, et le second est le plus vicieux :

    1. AUCUN module 4-bit. La recette croit charger un 27B quantifie ; s'il ne
       l'est pas, ou bien elle va deborder la VRAM, ou bien elle entraine tout
       autre chose que ce qui sera servi. Zero n'est pas « rien a verifier »,
       c'est un ecart -- un garde qui rend « ok » sur un modele vide est
       exactement le garde qu'on a paye 66 $ pour ne pas avoir.
    2. Un dtype qui n'est pas celui de l'entrainement. C'est la panne du
       2026-09-04 : fp16 dans les matmuls quantifies, bf16 partout ailleurs,
       aucun GradScaler pour rattraper le depassement.
    """
    counts = quantized_compute_dtypes(model)
    if not counts:
        return (
            "AUCUN module quantifie n'a ete trouve dans le modele charge. La "
            "recette croit partir d'un checkpoint 4-bit ; ce qui est charge "
            "n'en est pas un."
        )
    if set(counts) != {expected}:
        detail = ", ".join(f"{name} x{count}" for name, count in sorted(counts.items()))
        return (
            f"Les matmuls quantifies ne calculent pas en {expected} : {detail}. "
            f"L'entrainement, lui, est en {expected} (bf16=True). C'est le "
            "melange qui a fait diverger le run du 2026-09-04 -- fp16 sans "
            "GradScaler deborde a 65504 et rend NaN, et rien ne le signale."
        )
    return None
