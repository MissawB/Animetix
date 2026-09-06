"""Le point de depart de la recette : un checkpoint DEJA quantifie.

La recette partait de `Qwen/Qwen3.8-27B` (poids bf16, ~54 Go telecharges) et
quantifiait a la volee via un `BitsAndBytesConfig` passe dans
`model_init_kwargs`. Elle part maintenant de
`unsloth/Qwen3.8-27B-unsloth-bnb-4bit` (22,4 Go).

Le piege de ce changement n'est pas la taille, c'est l'INTERACTION. Quand le
checkpoint porte deja un `quantization_config` dans son `config.json` ET qu'on
passe un `BitsAndBytesConfig` explicite, `transformers` n'echoue pas et ne
fusionne pas : il IGNORE celui qu'on passe et garde celui du checkpoint, avec
pour seule trace un `warnings.warn` que 25 h de log noient. Une recette qui
continue de le passer decrit donc une quantification qui ne sera jamais
appliquee.

Ce fichier mesure ce fait sur la pile INSTALLEE plutot que de le supposer, puis
verifie la decision qu'on en tire.
"""

import ast
import pathlib
import textwrap
import types
import warnings

import torch

from scripts.training.base_quantization import (
    build_model_init_kwargs,
    is_already_quantized,
)

# --- Le fait, MESURE sur la pile installee --------------------------------


def test_transformers_ignores_a_passed_config_when_the_checkpoint_carries_one():
    """La reponse a « erreur ? ecrasement silencieux ? avertissement ignore ? ».

    On appelle la fonction que `from_pretrained` appelle
    (`transformers/quantizers/auto.py`, `get_hf_quantizer` ->
    `merge_quantization_configs`) avec un config de checkpoint et un config
    d'appel VOLONTAIREMENT differents. Si un jour transformers se mettait a
    honorer celui qu'on passe, ce test rougit et la decision ci-dessous doit
    etre relue -- pas conservee telle quelle."""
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

    # Ni erreur, ni fusion : les DEUX attributs qu'on a poses differents sont
    # revenus a la valeur du checkpoint.
    assert merged.bnb_4bit_quant_type == "nf4", (
        "transformers a honore le quant_type passe a from_pretrained : la "
        "raison d'etre de ce module tombe, relire la decision."
    )
    assert merged.bnb_4bit_use_double_quant is True
    # Et la seule trace est un avertissement -- pas une exception.
    assert any(
        "already has a `quantization_config`" in str(w.message) for w in caught
    ), f"aucun avertissement emis : {[str(w.message) for w in caught]}"


def test_the_prequantized_fact_is_read_where_transformers_reads_it():
    """`is_already_quantized` doit lire EXACTEMENT le meme fait que
    `get_hf_quantizer` (`pre_quantized = hasattr(config, "quantization_config")`),
    pas une heuristique sur le nom du depot -- un nom peut mentir, la config
    non."""
    import inspect
    import pathlib
    import sys
    import sysconfig

    candidates = [
        pathlib.Path(sysconfig.get_paths()[key])
        / "transformers"
        / "quantizers"
        / "auto.py"
        for key in ("purelib", "platlib")
    ]
    candidates += list(
        pathlib.Path(sys.prefix).glob(
            "**/site-packages/transformers/quantizers/auto.py"
        )
    )
    source = None
    for candidate in candidates:
        if candidate.is_file():
            source = candidate.read_text(encoding="utf-8", errors="replace")
            break
    assert source is not None, (
        "transformers est installe mais sa source est introuvable : le garde "
        "se sauterait lui-meme alors qu'il a de quoi mesurer."
    )
    assert 'pre_quantized = hasattr(config, "quantization_config")' in source
    # Et notre lecture est la meme. Verifie sur l'AST du CORPS, docstring
    # exclue : la seule chaine que la decision a le droit de connaitre est
    # "quantization_config". Une mutation vers une heuristique de nom
    # (`return "4bit" in repo`) introduit une autre chaine, et rougit ici.
    import ast

    tree = ast.parse(textwrap.dedent(inspect.getsource(is_already_quantized)))
    body = tree.body[0].body
    if isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant):
        body = body[1:]  # docstring
    strings = {
        node.value
        for statement in body
        for node in ast.walk(statement)
        if isinstance(node, ast.Constant) and isinstance(node.value, str)
    }
    assert strings == {"quantization_config"}, (
        "la decision connait d'autres chaines que le nom de l'attribut de "
        f"config : {sorted(strings)}. Une heuristique sur le nom du depot "
        "(« -4bit », « bnb ») ferait mentir un depot mal nomme."
    )


# --- La decision qu'on en tire --------------------------------------------


def _prequantized_config():
    """Un config de la forme que rend `AutoConfig.from_pretrained` sur un
    checkpoint bnb-4bit : l'attribut existe, c'est tout ce qui compte."""
    return types.SimpleNamespace(
        quantization_config={
            "quant_method": "bitsandbytes",
            "load_in_4bit": True,
            "bnb_4bit_quant_type": "nf4",
        }
    )


def test_no_bitsandbytes_config_is_handed_to_an_already_quantized_base():
    kwargs = build_model_init_kwargs(_prequantized_config(), torch.bfloat16)

    assert "quantization_config" not in kwargs, (
        "la recette repasse un BitsAndBytesConfig a un checkpoint qui en porte "
        "deja un : transformers l'ignore (voir le test mesure ci-dessus) et la "
        "recette decrit alors une quantification qui n'est jamais appliquee."
    )


def test_the_full_weights_base_is_still_quantized_on_the_fly():
    """Le chemin ne doit PAS disparaitre : `TRAIN_BASE_MODEL` reste
    surchargeable, et pointer un depot de poids pleins sans quantifier ferait
    tenir 54 Go de bf16 en VRAM -- OOM immediat sur toute carte visee."""
    kwargs = build_model_init_kwargs(types.SimpleNamespace(), torch.bfloat16)

    quantization = kwargs.get("quantization_config")
    assert quantization is not None, (
        "un depot de poids pleins ne serait plus quantifie du tout : 54 Go de "
        "bf16 en VRAM."
    )
    assert quantization.load_in_4bit is True
    assert quantization.bnb_4bit_quant_type == "nf4"
    assert quantization.bnb_4bit_use_double_quant is True
    assert quantization.bnb_4bit_compute_dtype == torch.bfloat16


def test_the_compute_dtype_travels_with_the_rest_in_both_cases():
    """`dtype` et `trust_remote_code` ne dependent pas du point de depart : les
    perdre sur la branche pre-quantifiee chargerait en fp32 par defaut."""
    for base_config in (types.SimpleNamespace(), _prequantized_config()):
        kwargs = build_model_init_kwargs(base_config, torch.bfloat16)
        assert kwargs["dtype"] == torch.bfloat16
        assert kwargs["trust_remote_code"] is True


# --- Un LoRA entraine sur du 4-bit s'applique-t-il a la meme architecture ? --
#
# La question n'est pas rhetorique : c'est elle qui decide si l'adaptateur
# publie pourra etre converti en GGUF contre la config de poids PLEINS que
# `export_otaku_adapter.sh` donne a `convert_lora_to_gguf.py`. Si les noms de
# modules ciblables changeaient entre les deux points de depart, le
# convertisseur ne saurait plus a quoi rattacher les tenseurs -- et rien en
# aval ne le dirait (ce depot a deja vu convert + ollama create + ollama run
# sortir tous en code 0 sur un adaptateur inutilisable).
#
# On la tranche ICI, sans GPU : `replace_with_bnb_linear` s'execute sur CPU, et
# `get_peft_model` rend les cles reelles de l'etat sauvegarde.


def _script_target_modules() -> list:
    """Les `target_modules` REELS de la recette, lus dans son AST -- pas une
    liste recopiee qui divergerait au premier changement."""
    import ast

    script = (
        pathlib.Path(__file__).resolve().parents[2]
        / "scripts"
        / "training"
        / "train_otaku_qwen38.py"
    ).read_text(encoding="utf-8")
    for node in ast.walk(ast.parse(script)):
        if (
            isinstance(node, ast.Call)
            and getattr(node.func, "id", None) == "LoraConfig"
        ):
            for keyword in node.keywords:
                if keyword.arg == "target_modules":
                    return [element.value for element in keyword.value.elts]
    raise AssertionError("LoraConfig(target_modules=...) introuvable dans la recette")


def _adapter_keys(model, target_modules):
    from peft import LoraConfig, get_peft_model

    peft_model = get_peft_model(
        model, LoraConfig(r=4, target_modules=target_modules, task_type=None)
    )
    return sorted(key for key in peft_model.state_dict() if "lora_" in key)


def _toy_model(target_modules):
    import torch.nn as nn

    class Block(nn.Module):
        def __init__(self):
            super().__init__()
            for name in target_modules:
                setattr(self, name, nn.Linear(8, 8))
            # Les noms fusionnes de la tour vision, qui ne doivent JAMAIS etre
            # matches par la recette.
            self.qkv = nn.Linear(8, 24)
            self.linear_fc1 = nn.Linear(8, 8)

    class Model(nn.Module):
        def __init__(self):
            super().__init__()
            self.layers = nn.ModuleList([Block()])
            self.lm_head = nn.Linear(8, 8)

    return Model()


def test_the_adapter_keys_are_the_same_on_4bit_and_on_full_weights():
    """Reponse mesuree : `bitsandbytes` remplace `nn.Linear` par
    `bnb.nn.Linear4bit` SOUS LE MEME NOM
    (`transformers/integrations/bitsandbytes.py` :
    `model._modules[name] = bnb.nn.Linear4bit(...)`), donc `target_modules`
    matche a l'identique et l'etat sauvegarde porte les memes cles. C'est ce
    qui rend l'adaptateur convertible contre la config de poids pleins que
    `export_otaku_adapter.sh` passe a convert_lora_to_gguf.py."""
    from transformers import BitsAndBytesConfig
    from transformers.integrations.bitsandbytes import replace_with_bnb_linear

    targets = _script_target_modules()

    on_full_weights = _adapter_keys(_toy_model(targets), targets)

    quantized = _toy_model(targets)
    quantized = replace_with_bnb_linear(
        quantized,
        modules_to_not_convert=["lm_head"],
        quantization_config=BitsAndBytesConfig(
            load_in_4bit=True,
            bnb_4bit_quant_type="nf4",
            llm_int8_skip_modules=["lm_head"],
        ),
    )
    # Anti-vacuite : sans ca, un `replace_with_bnb_linear` devenu sans effet
    # ferait passer le test en comparant deux fois le meme modele.
    replaced = {
        type(module).__name__
        for name, module in quantized.named_modules()
        if name.endswith(tuple(targets))
    }
    assert replaced == {"Linear4bit"}, (
        "les modules cibles n'ont pas ete quantifies : la comparaison "
        f"ci-dessous ne prouverait rien ({replaced})."
    )

    on_4bit = _adapter_keys(quantized, targets)

    assert on_full_weights == on_4bit, (
        "les cles de l'adaptateur different selon le point de depart : "
        "convert_lora_to_gguf.py ne saurait plus a quoi rattacher les "
        "tenseurs, et rien en aval ne le dirait.\n"
        f"poids pleins : {on_full_weights}\n4-bit        : {on_4bit}"
    )
    assert on_4bit, "aucune cle LoRA : le harnais ne mesure rien"
    # Et la tour vision reste hors du LoRA, des deux cotes.
    assert not any(
        fragment in key for key in on_4bit for fragment in (".qkv.", ".linear_fc1.")
    ), "la recette matche des modules fusionnes de la tour vision"


# ---------------------------------------------------------------------------
# LE DTYPE DE CALCUL DES MATMULS QUANTIFIES
#
# Ce bloc est ne du run du 2026-09-04 : 36 h 50 de L40S, 1207 pas, un
# adaptateur entierement NaN. `unsloth/Qwen3.8-27B-unsloth-bnb-4bit` annonce
# `bnb_4bit_compute_dtype: float16` la ou `Qwen/Qwen3.8-27B` est nativement
# `bfloat16` -- le repack 4-bit a change de dtype. La recette entraine en
# `bf16=True`, donc les matmuls quantifies tournaient en fp16 pendant que tout
# le reste etait en bf16, SANS GradScaler (c'est un mecanisme fp16, que
# `bf16=True` n'active pas). fp16 deborde a 65504.
#
# Rien dans la chaine ne le disait. C'est ce que ces tests changent.
# ---------------------------------------------------------------------------

from scripts.training.base_quantization import (  # noqa: E402
    TRAINING_COMPUTE_DTYPE_NAME,
    compute_dtype_mismatch,
    declared_compute_dtype,
    force_compute_dtype,
    quantized_compute_dtypes,
)

# La config REELLE du depot, recopiee du config.json de
# unsloth/Qwen3.8-27B-unsloth-bnb-4bit lu le 2026-09-06. Recopiee et non
# telechargee : ces tests doivent tourner hors ligne, et ce qui est mesure ici
# est la DECISION qu'on tire de cette forme, pas la disponibilite du Hub.
UNSLOTH_QUANTIZATION_CONFIG = {
    "quant_method": "bitsandbytes",
    "load_in_4bit": True,
    "bnb_4bit_quant_type": "nf4",
    "bnb_4bit_use_double_quant": True,
    "bnb_4bit_compute_dtype": "float16",
}


def _quantized_config():
    return types.SimpleNamespace(
        quantization_config=dict(UNSLOTH_QUANTIZATION_CONFIG),
        torch_dtype="float16",
    )


def test_the_real_unsloth_checkpoint_announces_float16():
    """La premisse de tout ce bloc. Si elle cesse d'etre vraie -- Unsloth
    republie en bf16 -- la correction devient inutile et doit etre relue, pas
    conservee par inertie."""
    assert UNSLOTH_QUANTIZATION_CONFIG["bnb_4bit_compute_dtype"] == "float16"
    assert declared_compute_dtype(_quantized_config()) == "float16"


def test_the_compute_dtype_is_corrected_in_place_and_the_change_is_reported():
    """On CORRIGE la config du checkpoint : c'est le seul objet que
    `from_pretrained` lira. En passer une autre ne ferait rien (voir le
    docstring du module)."""
    config = _quantized_config()
    before = force_compute_dtype(config)
    assert before == "float16", "l'ancienne valeur doit etre RENDUE, pas avalee"
    assert declared_compute_dtype(config) == TRAINING_COMPUTE_DTYPE_NAME
    assert config.quantization_config["bnb_4bit_compute_dtype"] == "bfloat16"


def test_nothing_is_touched_on_a_full_weights_checkpoint():
    """Sur des poids pleins il n'y a rien a corriger : c'est nous qui posons le
    BitsAndBytesConfig, deja en bf16. La fonction doit le DIRE en rendant None,
    pour que la recette n'annonce pas une correction qui n'a pas eu lieu."""
    config = types.SimpleNamespace()
    assert force_compute_dtype(config) is None
    assert declared_compute_dtype(config) is None


# --- Le garde, qui lit les MODULES et non la config ------------------------


class _FakeLinear4bit:
    def __init__(self, compute_dtype):
        self.compute_dtype = compute_dtype


class _FakeModel:
    """Le minimum de l'interface `nn.Module` que le garde utilise."""

    def __init__(self, *modules):
        self._modules_list = modules

    def modules(self):
        return iter(self._modules_list)


def test_the_guard_reads_the_modules_not_the_config():
    """LA raison d'etre du garde : entre la config corrigee et les modules
    construits il y a `merge_quantization_configs`, TRL et deux majeures de
    transformers. Une correction peut s'y perdre en silence."""
    model = _FakeModel(_FakeLinear4bit(torch.bfloat16), _FakeLinear4bit(torch.bfloat16))
    assert quantized_compute_dtypes(model) == {"bfloat16": 2}
    assert compute_dtype_mismatch(model) is None


def test_the_guard_refuses_the_exact_state_that_burned_36_hours():
    model = _FakeModel(_FakeLinear4bit(torch.float16), _FakeLinear4bit(torch.float16))
    reason = compute_dtype_mismatch(model)
    assert reason is not None, (
        "le garde a laisse passer fp16 dans les matmuls quantifies : c'est "
        "exactement l'etat du run du 2026-09-04."
    )
    assert "float16" in reason and "bfloat16" in reason


def test_a_single_stray_module_is_enough_to_refuse():
    """Un seul module au mauvais dtype empoisonne la passe avant : un NaN se
    propage. Le garde ne doit pas se contenter de la majorite."""
    model = _FakeModel(
        _FakeLinear4bit(torch.bfloat16),
        _FakeLinear4bit(torch.bfloat16),
        _FakeLinear4bit(torch.float16),
    )
    assert compute_dtype_mismatch(model) is not None


def test_a_model_with_no_quantized_module_is_an_ECART_not_a_pass():
    """Zero module 4-bit n'est pas « rien a verifier ».

    Un garde qui rend « ok » sur un modele vide est precisement le garde qu'on
    a paye 66 $ pour ne pas avoir : il serait vert dans le cas ou la recette
    ne charge pas du tout ce qu'elle croit charger.
    """
    assert compute_dtype_mismatch(_FakeModel()) is not None
    assert "AUCUN" in compute_dtype_mismatch(_FakeModel())


def test_modules_without_a_compute_dtype_are_simply_ignored():
    """Un modele porte des centaines de modules ordinaires (normalisations,
    embeddings) : seuls les modules 4-bit ont un `compute_dtype`."""
    model = _FakeModel(
        types.SimpleNamespace(),
        _FakeLinear4bit(torch.bfloat16),
        types.SimpleNamespace(),
    )
    assert quantized_compute_dtypes(model) == {"bfloat16": 1}
    assert compute_dtype_mismatch(model) is None


# --- Le lien avec la recette ----------------------------------------------


RECIPE = (
    pathlib.Path(__file__).resolve().parents[2]
    / "scripts"
    / "training"
    / "train_otaku_qwen38.py"
)


def _recipe_tree():
    return ast.parse(RECIPE.read_text(encoding="utf-8"))


def _line_of_call(tree, function_name):
    """La ligne du PREMIER appel REEL a `function_name`, ou None.

    Sur l'AST, et c'est tout l'interet : une recherche de texte trouve aussi
    le nom dans un commentaire ou dans un message d'erreur. La campagne de
    mutation du 2026-09-06 l'a montre -- commenter l'appel
    (`mismatch = None  # compute_dtype_mismatch(trainer.model)`) laissait ce
    test entierement vert, alors que le garde ne s'executait plus.
    """
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            name = getattr(node.func, "id", None) or getattr(node.func, "attr", None)
            if name == function_name:
                return node.lineno
    return None


def test_the_recipe_corrects_then_verifies_in_that_order():
    """L'ORDRE est la garantie. Corriger sans verifier, c'est ce qu'on croyait
    faire ; verifier apres `train()`, c'est ce qu'on a paye."""
    tree = _recipe_tree()
    forced = _line_of_call(tree, "force_compute_dtype")
    checked = _line_of_call(tree, "compute_dtype_mismatch")
    trained = _line_of_call(tree, "train")
    passed = RECIPE.read_text(encoding="utf-8").index(
        'model_init_kwargs["config"] = base_config'
    )
    assert forced is not None, "la recette ne corrige plus le dtype du checkpoint"
    assert checked is not None, (
        "la recette n'appelle plus compute_dtype_mismatch : plus rien ne "
        "verifie ce que les modules portent vraiment."
    )
    assert trained is not None
    assert forced < checked < trained, (
        "le garde de dtype doit tomber entre la correction et l'entrainement ; "
        "apres `train()`, il ne rend pas les heures."
    )
    assert passed > 0, "la config corrigee n'est plus passee a from_pretrained"


def test_the_recipe_actually_REFUSES_on_a_mismatch():
    """La presence de l'appel ne prouve rien si son resultat est ignore.

    Trouve par mutation : neutraliser la condition (`if mismatch is not None:`
    -> `if False:`) laissait la suite verte. Le garde aurait mesure, dit, et
    laisse partir 36 h de GPU.
    """
    tree = _recipe_tree()
    guards = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.If)
        and any(isinstance(inner, ast.Raise) for inner in ast.walk(node))
        and "mismatch" in ast.dump(node.test)
    ]
    assert guards, (
        "aucune branche ne LEVE sur `mismatch` : le resultat du garde de dtype "
        "est calcule puis ignore."
    )
    raised = [
        inner
        for guard in guards
        for inner in ast.walk(guard)
        if isinstance(inner, ast.Raise)
    ]
    names = {
        getattr(r.exc.func, "id", None) for r in raised if isinstance(r.exc, ast.Call)
    }
    assert "SystemExit" in names, (
        f"le refus ne sort pas du programme (leve : {names}) : sur HF Jobs, "
        "un garde qui n'arrete pas le processus n'arrete rien."
    )
