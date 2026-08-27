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
