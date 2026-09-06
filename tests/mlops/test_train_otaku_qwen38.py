"""Gardes statiques sur la recette d'entraînement.

Aucun de ces pièges ne lève d'erreur à l'exécution : ils produisent un
adaptateur qui s'entraîne proprement et que personne ne peut servir. C'est
exactement ce qui s'est passé en juillet.
"""

import ast
import os
import pathlib
import re
import subprocess
import sys
import sysconfig
import types

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
TRAINING_DIR = REPO_ROOT / "scripts" / "training"
SCRIPT_PATH = TRAINING_DIR / "train_otaku_qwen38.py"

SCRIPT = SCRIPT_PATH.read_text(encoding="utf-8")

# OU COMMENCE « LA QUEUE ». Ces tests decoupaient sur `trainer.train()` et
# executaient tout ce qui suivait. Depuis le 2026-09-06 cet appel est enveloppe
# d'un `try/except DivergenceAbort` (le garde de divergence, ne a du run qui a
# paye 25 h de L40S sur des poids NaN) : le texte qui suit `trainer.train()`
# commence donc par un `except` et n'est plus une suite Python autonome.
#
# Le marqueur est un commentaire POSE DANS LA RECETTE, pas une ligne de code
# choisie au hasard : il dit ou commence la publication, ce qui est exactement
# ce que ces tests mesurent. `PUBLICATION_TAIL` reste ce qu'il a toujours ete
# -- tout ce qui peut publier -- et le rattrapage de divergence en est
# volontairement EXCLU, puisqu'il sort avant d'y arriver. Sa propre garantie
# (il sort, donc il ne publie pas) vit dans tests/mlops/test_divergence_guard.py.
TAIL_MARKER = "# --- QUEUE DE PUBLICATION"
assert TAIL_MARKER in SCRIPT, (
    "le marqueur de queue de publication a disparu de la recette : ces tests "
    "ne savent plus quelle portion executer, et un `pass` glisse a la place "
    "d'une publication passerait inapercu."
)
PUBLICATION_TAIL = SCRIPT[SCRIPT.index(TAIL_MARKER) :]


DOCKERFILE_LLM = REPO_ROOT / "deploy" / "Dockerfile.llm"

# Un LoRA est lié à l'architecture de sa base : le garde qui suit existe pour
# que la base d'ENTRAÎNEMENT reste celle que l'image SERT. En juillet,
# l'adaptateur publié visait Qwen2.5-7B alors que le produit servait autre
# chose ; il ne pouvait être chargé nulle part.
#
# Ce garde cherchait la chaîne `"Qwen/Qwen3.8-27B"`. Depuis que la recette part
# du checkpoint DÉJÀ quantifié (`unsloth/Qwen3.8-27B-unsloth-bnb-4bit`, 22,4 Go
# contre ~54), cette chaîne n'est plus la bonne — mais la remplacer par une
# autre chaîne en dur ne garderait toujours rien : elle serait vraie le jour où
# on l'écrit et muette ensuite. Ce qui doit tenir, c'est la RELATION : la base
# d'entraînement est le modèle derrière le tag que `deploy/Dockerfile.llm` bake,
# ou une quantification de ce modèle-là.

# Ronde 3 (2026-08-27) : LISTE BLANCHE, pas « contient un marqueur ».
#
# La première version aplatissait le nom (`re.sub(r"[^a-z0-9]", "", ...)`) puis
# demandait qu'un marqueur de quantification apparaisse N'IMPORTE OÙ dans ce qui
# reste. Cinq dépôts passaient la suite entière sans faire rougir un test :
#
#   Qwen/Qwen3.8-27B-Instruct-bnb-4bit      -> reste « instructbnb4bit »
#   Qwen/Qwen3.8-27B-Thinking-int4          -> reste « thinkingint4 »
#   somebody/Qwen3.8-27B-abliterated-AWQ    -> reste « abliteratedawq »
#   evil/qwen3827b-totally-different-gptq   -> le préfixe aplati matche
#   Qwen/Qwen3.8-27Beta-4bit                -> « eta4bit » contient « 4bit »
#
# Ce ne sont pas la panne de juillet stricte (l'autre famille reste attrapée) :
# c'est « même famille, même taille, AUTRES POIDS, quantifiés ». Un LoRA entraîné
# là se charge sans erreur sur la base servie et dégrade la qualité en silence.
#
# Le nom est donc découpé en SEGMENTS, et chaque segment qui suit l'identité doit
# être dans une liste blanche. Un segment inconnu — `instruct`, `thinking`,
# `abliterated` — vaut « autre modèle ».

# Segments neutres : un miroir de dépôt, pas un autre entraînement.
NEUTRAL_TOKENS = frozenset({"unsloth"})
# Segments qui SIGNENT une quantification.
QUANTIZATION_TOKENS = frozenset(
    {"bnb", "4bit", "8bit", "int4", "int8", "nf4", "fp4", "awq", "gptq", "gguf"}
)


def _model_tokens(name: str) -> list:
    """Le nom d'un modèle, découpé sur ses séparateurs de segments.

        `Qwen/Qwen3.8-27B-unsloth-bnb-4bit` -> ['qwen3.8', '27b', 'unsloth', 'bnb', '4bit']
        `qwen3.8:27b`                       -> ['qwen3.8', '27b']

    Le point est CONSERVÉ : il fait partie du numéro de version (`qwen3.8`),
    alors que `-`, `_` et `:` séparent des segments. C'est ce qui distingue
    `27b` de `27beta`, et ce qui empêche un nom aplati de faire passer
    `qwen3827b-totally-different` pour le modèle servi."""
    basename = name.rsplit("/", 1)[-1].lower()
    return [token for token in re.split(r"[-_:]+", basename) if token]


def _served_model_tokens() -> list:
    """Les segments du modèle derrière le tag que l'image bake."""
    dockerfile = DOCKERFILE_LLM.read_text(encoding="utf-8")
    match = re.search(r"^ARG OLLAMA_MODEL=(?P<tag>\S+)", dockerfile, re.MULTILINE)
    assert match, "ARG OLLAMA_MODEL a disparu de deploy/Dockerfile.llm"
    return _model_tokens(match.group("tag"))


def _relation_to_served(repo: str, served: list) -> str:
    """« même modèle », « quantification » ou « autre modèle »."""
    tokens = _model_tokens(repo)
    # L'identité doit matcher SEGMENT PAR SEGMENT : `27beta` n'est pas `27b`.
    if tokens[: len(served)] != served:
        return "autre modele"
    remainder = tokens[len(served) :]
    # Un seul segment hors liste blanche suffit : `instruct`, `thinking`,
    # `abliterated`, `distill`... désignent d'autres poids.
    if any(token not in NEUTRAL_TOKENS | QUANTIZATION_TOKENS for token in remainder):
        return "autre modele"
    if any(token in QUANTIZATION_TOKENS for token in remainder):
        return "quantification"
    return "meme modele"


def _training_base_default() -> str:
    """Le dépôt par défaut, lu dans l'AST — pas par un regex sur tout le
    fichier. La valeur qui compte est le DÉFAUT du `os.getenv`, pas une chaîne
    qui traînerait dans un commentaire ou un docstring."""
    for node in ast.walk(ast.parse(SCRIPT)):
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == "TRAIN_BASE_MODEL"
            for target in node.targets
        ):
            call = node.value
            assert isinstance(call, ast.Call), (
                "TRAIN_BASE_MODEL n'est plus résolu par un appel : la valeur "
                "n'est plus surchargeable."
            )
            assert getattr(call.func, "attr", None) == "getenv"
            name, default = call.args
            assert name.value == "TRAIN_BASE_MODEL", (
                f"la variable d'environnement lue est {name.value!r} : "
                "`BASE_MODEL` désigne déjà, dans l'export et le probe "
                "loué, le dépôt de poids pleins dont convert_lora_to_gguf.py "
                "lit la config."
            )
            return default.value
    raise AssertionError(
        "TRAIN_BASE_MODEL n'est plus défini dans train_otaku_qwen38.py"
    )


def test_trains_on_the_base_the_image_actually_serves():
    """L'intention du garde de juillet, mesurée sur la relation et non sur une
    chaîne : la base d'entraînement doit être le modèle que l'image sert, ou
    une quantification de ce modèle."""
    served = _served_model_tokens()
    base = _training_base_default()

    assert _relation_to_served(base, served) in ("meme modele", "quantification"), (
        f"la base d'entraînement ({base}) n'est ni le modèle que "
        f"deploy/Dockerfile.llm sert ni une quantification de celui-ci "
        f"({served}). Un LoRA entraîné là ne se chargera nulle part — c'est "
        "exactement la panne de juillet."
    )


def test_the_default_starting_point_is_the_prequantized_checkpoint():
    """Partir des poids pleins tire ~54 Go de bf16 pour n'en garder qu'un quart
    après quantification. Le checkpoint 4-bit du même modèle en pèse 22,4 — et
    ce n'est pas qu'un temps de téléchargement : c'est ce qui conditionne
    l'accès aux plateformes dont le stockage est contraint."""
    served = _served_model_tokens()
    base = _training_base_default()

    assert _relation_to_served(base, served) == "quantification", (
        f"le point de départ ({base}) n'est pas un checkpoint déjà quantifié : "
        "la recette retélécharge ~54 Go de poids pleins."
    )


def test_the_base_relation_refuses_a_different_model():
    """Anti-vacuité. Sans ce test, `_relation_to_served` pourrait rendre
    « quantification » pour n'importe quoi et les deux gardes ci-dessus
    passeraient sur la base de juillet."""
    served = _served_model_tokens()
    assert served == ["qwen3.8", "27b"], (
        "le tag servi par deploy/Dockerfile.llm a changé : les contre-exemples "
        f"ci-dessous ont été choisis pour {served!r} et doivent être relus."
    )

    for stranger in (
        "Qwen/Qwen2.5-7B-Instruct",  # la base de l'adaptateur de juillet
        "unsloth/Qwen2.5-7B-Instruct-bnb-4bit",
        "unsloth/Qwen3.5-9B-unsloth-bnb-4bit",  # l'autre famille servie ici
        "Qwen/Qwen3.8-27B-Instruct",  # même taille, autres poids
        "MissawB/otaku-qwen-7b-adapter",
        # Ronde 3 (2026-08-27). Les cinq ci-dessous sont le contre-exemple
        # RÉALISTE maintenant que le défaut est lui-même un dépôt quantifié :
        # même famille, même taille, AUTRES POIDS, et quantifiés. Un LoRA
        # entraîné là se charge sans la moindre erreur sur la base servie —
        # mêmes noms de modules, mêmes formes — et dégrade la qualité en
        # silence. Ça ne se verrait qu'à la barrière d'évaluation, ou jamais.
        "Qwen/Qwen3.8-27B-Instruct-bnb-4bit",
        "Qwen/Qwen3.8-27B-Thinking-int4",
        "somebody/Qwen3.8-27B-abliterated-AWQ",
        "evil/qwen3827b-totally-different-gptq",
        # Et celui-ci n'est même pas la même taille : `27Beta` n'est pas `27B`.
        "Qwen/Qwen3.8-27Beta-4bit",
    ):
        assert (
            _relation_to_served(stranger, served) == "autre modele"
        ), f"{stranger} passe pour la base servie : le garde ne garde rien."

    assert _relation_to_served("Qwen/Qwen3.8-27B", served) == "meme modele"
    # Segment neutre seul : un miroir de dépôt, pas une quantification. Le
    # distinguer est ce qui donne son sens au garde du DÉFAUT juste au-dessus.
    assert _relation_to_served("unsloth/Qwen3.8-27B", served) == "meme modele"
    assert (
        _relation_to_served("unsloth/Qwen3.8-27B-unsloth-bnb-4bit", served)
        == "quantification"
    )
    assert _relation_to_served("Qwen/Qwen3.8-27B-GGUF", served) == "quantification"


# --- Un seul nom pour deux dépôts, c'est une collision silencieuse ---------
#
# `BASE_MODEL` désigne, dans `export_otaku_adapter.sh` et `probe_ollama_adapter.sh`
# (le probe loué — le probe LOCAL a ses propres variables et ne lit jamais
# celle-ci), le dépôt HF dont `convert_lora_to_gguf.py` lit la config et le
# tokenizer pour mapper les noms de tenseurs — et il reste le dépôt de poids
# PLEINS. Le point
# de départ de l'entraînement, lui, est désormais un AUTRE dépôt. Garder un seul
# nom, c'est qu'un `export BASE_MODEL=...` fait pour l'un s'applique à l'autre
# sans que rien ne le dise.


def _resolve_base(environ: dict):
    """Exécute le bloc de résolution du point de départ avec l'environnement
    donné. Rend `(valeur, SystemExit ou None)`.

    Exécuté, pas relu : un `if False and ...` devant le refus laisserait la
    chaîne cherchée en place."""
    start = SCRIPT.index("TRAIN_BASE_MODEL = ")
    block = SCRIPT[start : SCRIPT.index("DATASET = ")]
    namespace = {
        "os": types.SimpleNamespace(
            getenv=lambda key, default=None: environ.get(key, default)
        )
    }
    raised = None
    try:
        exec(compile(block, "<base-resolution>", "exec"), namespace)  # noqa: S102
    except SystemExit as exc:
        raised = exc
    return namespace.get("TRAIN_BASE_MODEL"), raised


def test_an_empty_environment_falls_back_to_the_prequantized_default():
    """Contrôle d'anti-vacuité du harnais : sans lui, les deux tests suivants
    pourraient mesurer un bloc qui n'exécute rien."""
    value, raised = _resolve_base({})

    assert raised is None
    assert value == _training_base_default()


def test_the_training_base_is_overridable_under_its_own_name():
    value, raised = _resolve_base({"TRAIN_BASE_MODEL": "acme/some-other-checkpoint"})

    assert raised is None
    assert value == "acme/some-other-checkpoint"


def test_a_stale_BASE_MODEL_in_the_environment_is_refused():
    """`BASE_MODEL` posé dans l'environnement visait l'ancien nom de CETTE
    variable, ou le dépôt de poids pleins que l'export consomme. Les deux
    intentions sont incompatibles et aucune ne peut être devinée : on refuse au
    lieu de charger silencieusement le défaut."""
    value, raised = _resolve_base({"BASE_MODEL": "Qwen/Qwen3.8-27B"})

    assert isinstance(raised, SystemExit), (
        "un BASE_MODEL périmé dans l'environnement est ignoré en silence : "
        f"la base retenue serait {value!r} sans que personne ne le sache."
    )
    assert "TRAIN_BASE_MODEL" in str(raised)


def test_the_gguf_conversion_still_reads_the_full_weights_config():
    """`convert_lora_to_gguf.py` ne lit du répertoire `--base` que la config et
    le tokenizer, pour mapper les noms de tenseurs. Rien ici ne peut vérifier
    qu'il accepte une config bnb-4bit — elle porte un `quantization_config` et
    des `llm_int8_skip_modules` que cette chaîne ne lui a jamais donnés à lire —
    et le probe local qui a tranché le mécanisme l'a fait sur une config de
    poids PLEINS (`unsloth/Qwen3.5-0.8B`). Le chemin d'export garde donc la
    config non quantifiée : le changement de point de départ ne le traverse
    pas."""
    served = _served_model_tokens()
    for name in ("export_otaku_adapter.sh", "probe_ollama_adapter.sh"):
        text = (TRAINING_DIR / name).read_text(encoding="utf-8")
        match = re.search(
            r'^BASE_MODEL="\$\{BASE_MODEL:-(?P<repo>[^}"]+)\}"', text, re.MULTILINE
        )
        assert match, f"{name} ne pose plus de repli explicite pour BASE_MODEL"
        assert _relation_to_served(match.group("repo"), served) == "meme modele", (
            f"{name} donne à convert_lora_to_gguf.py la config de "
            f"{match.group('repo')}, qui n'est pas les poids pleins du modèle "
            "servi. Si c'est délibéré, il faut d'abord prouver que le "
            "convertisseur accepte cette config-là."
        )


# --- Le refus symétrique, EXÉCUTÉ, côté export ----------------------------
#
# Ronde 3 (2026-08-27). Le garde ci-dessus ne lit que le LITTÉRAL commité. Un
# `export BASE_MODEL=unsloth/…-bnb-4bit` posé dans le shell de la machine louée
# donnerait la config 4-bit à `convert_lora_to_gguf.py` sans qu'aucun garde ne
# parle — et ça ne se révélerait qu'à la conversion, APRÈS l'entraînement payé.
# La recette refuse déjà un `BASE_MODEL` périmé ; l'export doit refuser
# symétriquement un `BASE_MODEL` quantifié.


def _scripts_reading_base_model() -> list:
    """Les scripts shell qui lisent RÉELLEMENT `$BASE_MODEL`.

    Mesuré, parce que la prose s'était déjà trompée : elle comptait un probe de
    trop, alors que `probe_ollama_adapter_local.sh` a ses propres variables
    (`ADAPTER_BASE_MODEL`) et ne touche jamais à celle-ci. (La formule fautive
    n'est pas recopiée ici : ce fichier fait partie de ceux que le garde
    scanne.) Se tromper de
    périmètre dans le paragraphe qui JUSTIFIE le split des deux variables est
    exactement la dérive que le split devait éviter."""
    return sorted(
        path.name
        for path in TRAINING_DIR.glob("*.sh")
        if re.search(
            r'^BASE_MODEL="\$\{BASE_MODEL',
            path.read_text(encoding="utf-8"),
            re.MULTILINE,
        )
    )


def test_the_prose_matches_how_many_scripts_actually_read_BASE_MODEL():
    readers = _scripts_reading_base_model()
    assert readers == ["export_otaku_adapter.sh", "probe_ollama_adapter.sh"], (
        f"le périmètre de BASE_MODEL a changé : {readers}. Toute la prose qui "
        "le décrit doit être relue."
    )
    probes = [name for name in readers if name.startswith("probe_")]
    assert len(probes) == 1

    # La formule est COMPOSÉE à partir du compte mesuré, jamais écrite en dur :
    # ce fichier se scanne lui-même, et une chaîne littérale ferait rougir le
    # garde sur son propre message d'erreur.
    number_words = {2: "deux", 3: "trois", 4: "quatre"}
    overclaim = f"{number_words[len(probes) + 1]} probes"

    for path in (
        SCRIPT_PATH,
        SPEC_PATH,
        TRAINING_DIR / "export_otaku_adapter.sh",
        TRAINING_DIR / "probe_ollama_adapter.sh",
        pathlib.Path(__file__),
    ):
        # APLATI : la formule se coupe en fin de ligne dans les trois formats
        # (blockquote Markdown, commentaire Python, docstring), et un retour a
        # la ligne au milieu la rendait invisible a une recherche brute --
        # mutation constatee VERTE le 2026-08-27 avant cette ligne. On ote donc
        # les marqueurs de citation et on ecrase les blancs avant de chercher.
        # constatée verte le 2026-08-27 avant cette ligne.
        text = " ".join(
            path.read_text(encoding="utf-8").replace(">", " ").replace("#", " ").split()
        )
        assert overclaim not in text, (
            f"{path.name} annonce « {overclaim} » alors qu'un seul lit "
            f"BASE_MODEL ({probes[0]}). Se tromper de périmètre dans la prose "
            "qui justifie le split des deux variables est la dérive même que "
            "le split devait éviter."
        )


def _run_export_with(environ: dict):
    """Lance `export_otaku_adapter.sh` avec cet environnement.

    Rien n'est cloné, téléchargé ni publié : le refus visé est posé juste après
    l'affectation de `BASE_MODEL`, et le `: "${HF_TOKEN:?…}"` qui suit tue le
    script quelques lignes plus bas. HF_TOKEN est forcé à vide pour garantir
    cette borne même si le garde disparaissait."""
    import os
    import shutil
    import subprocess

    import pytest

    bash = shutil.which("bash")
    if bash is None:
        pytest.skip("bash introuvable sur cette machine")
    env = {**os.environ, "HF_TOKEN": ""}
    env.pop("BASE_MODEL", None)
    env.update(environ)
    return subprocess.run(
        [bash, str(TRAINING_DIR / "export_otaku_adapter.sh")],
        capture_output=True,
        text=True,
        timeout=60,
        env=env,
        cwd=str(REPO_ROOT),
    )


def test_the_export_refuses_a_quantized_BASE_MODEL_at_runtime():
    result = _run_export_with({"BASE_MODEL": "unsloth/Qwen3.8-27B-unsloth-bnb-4bit"})
    output = result.stdout + result.stderr

    assert result.returncode != 0, (
        "l'export accepte un BASE_MODEL quantifié : convert_lora_to_gguf.py "
        "recevrait une config bnb-4bit dont rien n'a prouvé qu'il sait la lire."
    )
    assert "TRAIN_BASE_MODEL" in output, (
        "le script s'arrête mais ne nomme pas la confusion : personne ne saura "
        f"qu'il fallait TRAIN_BASE_MODEL. sortie = {output}"
    )
    assert "HF_TOKEN" not in output, (
        "le script est allé jusqu'au contrôle du jeton : le refus arrive trop "
        f"tard, ou n'a pas eu lieu. sortie = {output}"
    )


def test_the_export_lets_the_full_weights_repo_through():
    """Anti-vacuité. Sans lui, un `exit 1` inconditionnel en tête de script
    ferait passer le test précédent."""
    result = _run_export_with({})
    output = result.stdout + result.stderr

    assert "TRAIN_BASE_MODEL" not in output, (
        "le refus se déclenche sur le dépôt de poids pleins légitime : "
        f"l'export ne peut plus tourner du tout. sortie = {output}"
    )
    assert result.returncode != 0 and "HF_TOKEN" in output, (
        "le script n'est pas allé jusqu'au contrôle du jeton : le harnais ne "
        f"prouve pas que c'est bien le refus qui a arrêté le cas précédent. "
        f"code={result.returncode} sortie = {output}"
    )


# --- La quantification se décide sur la config du dépôt, pas ici ----------


def _assignment(name: str):
    for node in ast.walk(ast.parse(SCRIPT)):
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == name
            for target in node.targets
        ):
            return node.value
    return None


def test_the_recipe_does_not_build_its_own_bitsandbytes_config():
    """Le point de départ étant déjà quantifié, un `BitsAndBytesConfig`
    construit ici serait IGNORÉ par `from_pretrained` — mesuré dans
    tests/mlops/test_base_quantization.py — tout en faisant croire le
    contraire à qui relit la recette."""
    calls = [
        node
        for node in ast.walk(ast.parse(SCRIPT))
        if isinstance(node, ast.Call)
        and getattr(node.func, "id", None) == "BitsAndBytesConfig"
    ]
    assert not calls, (
        "la recette reconstruit un BitsAndBytesConfig : sur un checkpoint déjà "
        "quantifié il ne sera jamais appliqué. La décision vit dans "
        "scripts/training/base_quantization.py."
    )


def test_the_model_init_kwargs_come_from_the_bases_own_config():
    """La décision doit dépendre de ce que le dépôt PORTE, donc d'un
    `AutoConfig` chargé depuis ce dépôt — pas d'une heuristique sur son nom ni
    d'un littéral figé."""
    value = _assignment("model_init_kwargs")
    assert (
        isinstance(value, ast.Call)
        and getattr(value.func, "id", None) == "build_model_init_kwargs"
    ), (
        "model_init_kwargs n'est plus construit par la source unique "
        "scripts/training/base_quantization.py."
    )

    base_config = _assignment("base_config")
    assert isinstance(base_config, ast.Call), "base_config n'est plus chargé"
    assert getattr(base_config.func, "attr", None) == "from_pretrained"
    assert getattr(base_config.func.value, "id", None) == "AutoConfig"
    assert (
        base_config.args
        and getattr(base_config.args[0], "id", None) == "TRAIN_BASE_MODEL"
    ), "la config interrogée n'est pas celle du point de départ retenu"


def test_sft_config_receives_those_kwargs():
    for node in ast.walk(ast.parse(SCRIPT)):
        if isinstance(node, ast.Call) and getattr(node.func, "id", None) == "SFTConfig":
            keywords = {kw.arg: kw.value for kw in node.keywords}
            assert "model_init_kwargs" in keywords, "SFTConfig ne les reçoit plus"
            assert (
                getattr(keywords["model_init_kwargs"], "id", None)
                == "model_init_kwargs"
            ), "SFTConfig reçoit d'autres kwargs que ceux qui viennent d'être décidés"
            return
    raise AssertionError("SFTConfig(...) introuvable dans le script")


def test_the_hub_repo_names_the_base_it_belongs_to():
    """`otaku-qwen-7b-adapter` contenait un LoRA sur une base qui n'était pas
    celle du nom. Le dépôt doit être honnête."""
    assert "otaku-qwen38-27b-adapter" in SCRIPT


def test_lora_targets_the_language_tower_only():
    """Cette base est multimodale. Les blocs vision utilisent des noms fusionnés
    (`qkv`, `proj`, `linear_fc*`) ; les matcher entraînerait l'encodeur visuel
    au passage, sans que rien ne le signale."""
    for module in (
        "q_proj",
        "k_proj",
        "v_proj",
        "o_proj",
        "gate_proj",
        "up_proj",
        "down_proj",
    ):
        assert f'"{module}"' in SCRIPT
    for forbidden in ('"qkv"', '"linear_fc1"', '"linear_fc2"'):
        assert forbidden not in SCRIPT


def test_model_init_kwargs_is_on_the_config_not_the_trainer():
    """Dans TRL courant, le passer à SFTTrainer lève TypeError. Le piège a déjà
    coûté une session.

    Les deux moitiés comptent : n'assertir que la présence dans la tranche
    config laissait passer la panne exacte que ce docstring nomme — le kwarg
    présent AUSSI sur le trainer."""
    config_block = SCRIPT[SCRIPT.index("SFTConfig(") : SCRIPT.index("peft_config")]
    assert "model_init_kwargs=" in config_block
    trainer_block = SCRIPT[
        SCRIPT.index("SFTTrainer(") : SCRIPT.index("trainer.train()")
    ]
    # Le signe `=` fait partie de la mesure. Sans lui, ce test cherchait un MOT
    # et rougissait sur un commentaire ou un message d'erreur qui nomme
    # `model_init_kwargs` -- ce qui est arrivé le 2026-09-06, où le garde de
    # dtype dit au lecteur où regarder. Ce qui casse TRL est le KWARG.
    assert (
        "model_init_kwargs=" not in trainer_block
    ), "model_init_kwargs est passé à SFTTrainer : TypeError au démarrage."


def test_the_sequence_length_is_capped_at_what_the_image_serves():
    """Sans `max_length` explicite, un exemple long peut faire déborder la
    mémoire d'un 27B QLoRA plusieurs heures après le départ. Et la borne n'est
    pas arbitraire : l'image sert `num_ctx 4096` (garde du budget VRAM,
    256 KiB par token) — entraîner au-delà apprendrait des longueurs que le
    service ne peut pas reproduire."""
    config_block = SCRIPT[SCRIPT.index("SFTConfig(") : SCRIPT.index("peft_config")]
    trained = re.search(r"max_length=(?P<value>\d+)", config_block)
    assert trained, "aucun max_length : la mémoire dépend de l'exemple le plus long"
    dockerfile = (
        pathlib.Path(__file__).resolve().parents[2] / "deploy" / "Dockerfile.llm"
    ).read_text(encoding="utf-8")
    served = re.search(r"PARAMETER num_ctx (?P<value>\d+)", dockerfile)
    assert served, "num_ctx a disparu de Dockerfile.llm"
    assert trained.group("value") == served.group("value")


def test_hf_token_is_read_explicitly():
    """Le CLI `hf` est authentifié en svc-n8n (lecture seule) ; le jeton
    d'écriture MissawB ne vit que dans l'environnement. S'appuyer sur
    l'authentification par défaut fait échouer le push APRÈS les heures payées."""
    assert re.search(
        r'os\.environ\[\s*"HF_TOKEN"\s*\]|os\.getenv\(\s*"HF_TOKEN"', SCRIPT
    )
    assert "hub_token" in SCRIPT


def test_a_smoke_mode_exists_and_is_opt_in():
    """`max_steps=100` en dur avait fait de CHAQUE run un test de fumée. Le mode
    doit exister — le probe de la Task 1 s'en sert — mais rester opt-in."""
    assert 'SMOKE = os.getenv("SMOKE"' in SCRIPT
    # La BRANCHE de fumee, pas la ligne entiere : le `else` porte desormais
    # le choix entre run reel et repetition de checkpoint. Ce que ce garde
    # protege est « la fumee borne a 5 pas et reste opt-in » ; la valeur du
    # run reel se mesure en EVALUANT l'expression, dans
    # tests/deploy/test_hf_job_stack_pinning.py.
    assert "max_steps=5 if SMOKE else" in SCRIPT


def test_the_documented_launch_installs_the_declared_dependencies():
    """Les dépendances vivent dans un bloc PEP 723 (`# /// script`), que SEUL
    `uv run` honore. Le docstring documentait `python scripts/training/...` :
    sur une machine louée fraîche, ce lancement meurt en
    `ModuleNotFoundError: torch` — après le pull de 18 Go du probe."""
    assert "# /// script" in SCRIPT, "les dépendances ne sont plus déclarées"
    start = SCRIPT.index('"""')
    docstring = SCRIPT[start : SCRIPT.index('"""', start + 3)]
    assert "uv run scripts/training/train_otaku_qwen38.py" in docstring
    assert "python scripts/training/train_otaku_qwen38.py" not in docstring


def test_the_adapter_is_written_to_disk_unconditionally():
    """Sans `save_model()` inconditionnel, RIEN n'écrit l'adaptateur en mode
    fumée (`max_steps=5` avec `save_steps=250` ne produit aucun checkpoint) et
    la conversion GGUF du probe échoue APRÈS le pull de 18 Go, le chargement
    GPU et les ~54 Go de safetensors. Sur le run réel, c'est le filet du push :
    un 401 à la publication ne doit pas réduire 25 h payées au dernier
    checkpoint à 250 pas."""
    tail = PUBLICATION_TAIL
    assert "trainer.save_model()" in tail, "aucun save_model() après train()"
    save = tail.index("trainer.save_model()")
    push = tail.index("trainer.push_to_hub()")
    assert save < push, "le save doit précéder le push, pas en dépendre"
    # Rien de conditionnel entre le début de la queue de publication et
    # l'écriture sur disque : c'est CE point qui a manqué, pas la présence de
    # l'appel. La tranche part du marqueur lui-même — donc du premier
    # caractère exécutable après le rattrapage de divergence.
    between = tail[:save]
    assert "if " not in between, (
        "save_model() est repassé sous condition : en mode fumée l'adaptateur "
        "ne serait plus écrit."
    )


def test_a_held_out_split_is_reserved_for_the_evaluation_gate():
    """La barrière d'évaluation de la Task 3 a besoin d'exemples que le modèle
    n'a jamais vus. Une graine fixe rend la découpe reproductible."""
    assert "train_test_split" in SCRIPT
    assert "seed=42" in SCRIPT


def test_the_held_out_split_is_persisted_where_the_gate_can_read_it():
    """Le split partait dans l'`eval_dataset` de TRL et n'était persisté nulle
    part : une fois le run terminé, ces ~788 exemples n'existaient plus pour
    personne, et la barrière retombait sur 3 questions codées en dur."""
    assert re.search(
        r'HELD_OUT_PATH = held_out_path\(SMOKE, os\.getenv\("HELD_OUT_PATH"\)\)',
        SCRIPT,
    ), "le chemin du jeu retenu n'est plus derive de la source unique"
    tail = SCRIPT[SCRIPT.index("train_test_split") :]
    assert "open(HELD_OUT_PATH" in tail, "le jeu retenu n'est écrit nulle part"
    assert "json.dumps" in tail


def test_the_gate_and_the_training_share_ONE_source_for_the_held_out():
    """Deux constantes dans deux fichiers, maintenues egales par un regex :
    le garde tenait, mais il ne pouvait rien dire du reste du contrat (fichier
    vide, fichier plus petit que demande, chemin de fumee). Le nom, la taille
    minimale et le producteur vivent maintenant dans scripts/training/held_out.py,
    importe par les DEUX."""
    training_dir = pathlib.Path(__file__).resolve().parents[2] / "scripts" / "training"
    evaluator = (training_dir / "evaluate_otaku_adapter.py").read_text(encoding="utf-8")
    assert (training_dir / "held_out.py").exists()
    for text, name in (
        (SCRIPT, "train_otaku_qwen38.py"),
        (evaluator, "evaluate_otaku_adapter.py"),
    ):
        assert re.search(
            r"^from held_out import", text, re.MULTILINE
        ), f"{name} n'importe plus la source unique du jeu retenu"
        assert (
            '"otaku-heldout' not in text
        ), f"{name} recopie le nom du fichier au lieu de l'importer"


def test_the_smoke_run_cannot_overwrite_a_real_held_out():
    """probe_ollama_adapter.sh lance SMOKE=1 : le split de fumee vient de
    `dataset.select(range(256))`, donc de lignes D'ENTRAINEMENT. Ecrit au
    chemin du vrai jeu retenu, il le remplace par cinq questions que le modele
    a vues."""
    assert "held_out_path(SMOKE" in SCRIPT, (
        "le chemin du jeu retenu ne depend pas de SMOKE : la fumee ecrit la ou "
        "le vrai jeu retenu est attendu."
    )
    tail = SCRIPT[SCRIPT.index("train_test_split") :]
    clobber = tail.index("refuse_to_clobber(")
    write = tail.index("open(HELD_OUT_PATH")
    assert clobber < write, (
        "le refus d'ecrasement arrive apres l'ouverture en ecriture : le "
        "fichier est deja tronque."
    )


# --- Le garde de sante doit survivre a l'execution DIRECTE ----------------
#
# Ronde de correction 1 (2026-08-26) : `from scripts.training.check_adapter_sane
# import scan_adapter` lisait bien dans le script, et TOUS les tests
# ci-dessus etaient verts -- parce qu'ils asserted uniquement du TEXTE. Le
# script est lance en execution directe (`uv run
# scripts/training/train_otaku_qwen38.py`, voir son docstring) : dans ce
# scenario, sys.path[0] est le repertoire du script (scripts/training), pas
# la racine du depot, et il n'existe ni scripts/__init__.py ni
# scripts/training/__init__.py. La forme "scripts.training.check_adapter_sane"
# y leve ModuleNotFoundError -- APRES save_model(), AVANT push_to_hub(), sur
# un run reel deja paye 25 h. Rien n'est publie, ni un adaptateur sain ni un
# adaptateur NaN, et le message ne dit rien de l'etat de l'adaptateur.
#
# Un test qui aurait cherche la chaine "from check_adapter_sane import" dans
# le source serait le meme defaut sous un autre nom : il passerait si
# quelqu'un deplacait le fichier ou ajoutait un __init__.py qui change la
# resolution. Les tests ci-dessous EXECUTENT l'import, dans un sous-processus
# dont sys.path[0] reproduit exactement l'execution directe.


def _extract_check_adapter_import_line() -> str:
    """La ligne d'import REELLEMENT presente dans le script -- pas une
    supposition sur sa forme."""
    for line in SCRIPT.splitlines():
        stripped = line.strip()
        if (
            stripped.startswith("from")
            and "check_adapter_sane" in stripped
            and "scan_adapter" in stripped
        ):
            return stripped
    raise AssertionError(
        "aucune ligne 'from ... check_adapter_sane import ... scan_adapter' "
        "trouvee dans train_otaku_qwen38.py"
    )


def _try_import_in_direct_execution(import_line: str) -> subprocess.CompletedProcess:
    """Reproduit le sys.path d'une execution directe
    (`uv run scripts/training/train_otaku_qwen38.py`) : sys.path[0] est le
    repertoire du script, PAS la racine du depot -- exactement ce que fait
    Python pour tout script lance directement."""
    code = (
        "import sys\n"
        f"sys.path.insert(0, {str(TRAINING_DIR)!r})\n"
        f"{import_line}\n"
        "print('IMPORT_OK')\n"
    )
    return subprocess.run(
        [sys.executable, "-c", code],
        cwd=str(TRAINING_DIR),
        capture_output=True,
        text=True,
        timeout=30,
    )


def test_the_import_actually_used_by_the_script_survives_direct_execution():
    """Le garde de test : execute L'IMPORT REEL du script, pas une chaine
    attendue. C'est celui-ci qui aurait attrape la regression -- tous les
    tests `in SCRIPT` ci-dessus restaient verts avec le bug en place."""
    import_line = _extract_check_adapter_import_line()

    result = _try_import_in_direct_execution(import_line)

    assert result.returncode == 0, (
        "L'import du garde de sante, tel qu'ecrit dans "
        "train_otaku_qwen38.py, echoue en execution directe -- exactement le "
        "scenario `uv run scripts/training/train_otaku_qwen38.py` : apres "
        "25 h payees et save_model(), avant push_to_hub().\n"
        f"import teste: {import_line}\n"
        f"stdout={result.stdout}\nstderr={result.stderr}"
    )
    assert "IMPORT_OK" in result.stdout


def test_the_package_qualified_form_fails_in_direct_execution():
    """Mutation n°1 : sans scripts/__init__.py ni scripts/training/__init__.py,
    la forme qualifiee par le paquet doit ECHOUER dans ce scenario -- sinon le
    test precedent ne prouverait rien de specifique a la bonne forme."""
    result = _try_import_in_direct_execution(
        "from scripts.training.check_adapter_sane import scan_adapter"
    )

    assert result.returncode != 0, (
        "la forme scripts.training.check_adapter_sane a reussi en execution "
        "directe -- le scenario reproduit ne correspond plus a `uv run "
        "scripts/training/train_otaku_qwen38.py`"
    )
    assert "ModuleNotFoundError" in result.stderr


def test_the_sibling_form_succeeds_in_direct_execution():
    """Mutation n°2 : la forme frere doit REUSSIR -- sans ce test, un
    sys.path mal reconstruit pourrait faire echouer les DEUX formes et le
    test precedent passerait pour une mauvaise raison."""
    result = _try_import_in_direct_execution(
        "from check_adapter_sane import scan_adapter"
    )

    assert result.returncode == 0, result.stderr
    assert "IMPORT_OK" in result.stdout


# --- L'evaluation est le pas qui deborde, et la fumee ne l'exercait pas ----
#
# `per_device_eval_batch_size` n'etait pas pose : il vaut 8 par defaut, alors
# que le lot d'entrainement est a 1 parce que la memoire est tendue. A
# max_length=4096 sur un vocabulaire de 152 k, un lot d'evaluation produit
# ~10 Go de logits upcastes en fp32 par la loss. Et `transformers` EVALUE
# AVANT DE SAUVEGARDER : avec eval_steps et save_steps tous deux a 250, l'OOM
# tombe vers l'heure 5, AVANT le premier checkpoint -- 5 h payees, zero
# artefact. La repetition generale ne pouvait pas l'attraper : le mode fumee
# sautait deliberement l'evaluation.


def _config_block() -> str:
    """La tranche `SFTConfig(...)` SANS ses commentaires.

    Ce bloc est plus commente que code : un commentaire qui cite
    `push_to_hub=True` ou `hub_strategy="every_save"` pour expliquer pourquoi
    on ne les veut PAS ferait lire au test la valeur inverse de celle qui est
    reellement passee."""
    block = SCRIPT[SCRIPT.index("SFTConfig(") : SCRIPT.index("peft_config")]
    return "\n".join(
        line for line in block.splitlines() if not line.lstrip().startswith("#")
    )


def _smoke_value(expr: str):
    """Valeur d'une expression `X if SMOKE else Y` du script, SMOKE=True."""
    return eval(expr.strip(), {"__builtins__": {}}, {"SMOKE": True})  # noqa: S307


def test_the_eval_batch_is_pinned_like_the_train_batch():
    """Non pose, il vaut 8 -- huit fois le lot d'entrainement, sur le seul
    chemin qui materialise les logits de tout le lot."""
    config_block = _config_block()
    train = re.search(r"per_device_train_batch_size=(?P<v>\d+)", config_block)
    assert train, "per_device_train_batch_size a disparu"
    evaluated = re.search(r"per_device_eval_batch_size=(?P<v>\d+)", config_block)
    assert evaluated, (
        "per_device_eval_batch_size n'est pas pose : il retombe au defaut de "
        "transformers (8) alors que l'entrainement tourne a "
        f"{train.group('v')} par manque de memoire."
    )
    assert int(evaluated.group("v")) <= int(train.group("v")), (
        "le lot d'evaluation depasse le lot d'entrainement : l'evaluation "
        "materialise les logits de tout le lot, elle deborde avant lui."
    )


def test_the_smoke_run_exercises_at_least_one_evaluation():
    """Le mode fumee est la repetition generale du run de 25 h. Sauter
    l'evaluation, c'est sauter exactement l'etape qui explose."""
    config_block = _config_block()
    strategy = re.search(r"eval_strategy=(?P<expr>[^,\n]+)", config_block)
    assert strategy, "eval_strategy a disparu"
    assert (
        _smoke_value(strategy.group("expr")) == "steps"
    ), "la fumee n'evalue pas : elle ne peut pas attraper l'OOM d'evaluation."

    smoke_eval_steps = _smoke_value(
        re.search(r"eval_steps=(?P<expr>[^,\n]+)", config_block).group("expr")
    )
    smoke_max_steps = _smoke_value(
        re.search(r"max_steps=(?P<expr>[^,\n]+)", config_block).group("expr")
    )
    assert smoke_eval_steps <= smoke_max_steps, (
        f"eval_steps={smoke_eval_steps} > max_steps={smoke_max_steps} en fumee : "
        "aucune evaluation ne se declenche."
    )

    trainer_block = SCRIPT[
        SCRIPT.index("SFTTrainer(") : SCRIPT.index("trainer.train()")
    ]
    assert (
        "eval_dataset=None" not in trainer_block
    ), "eval_dataset est annule (en fumee ou ailleurs) : rien n'est evalue."
    assert "eval_dataset=eval_dataset" in trainer_block


# --- Le modèle et le tokenizer doivent avoir la MÊME permission -----------
#
# Mesuré dans trl 1.12.0 (`trl/trainer/sft_trainer.py`, la version que le job
# épingle) : `SFTConfig` y a gagné un champ `trust_remote_code`, à `False` par
# défaut, et le trainer s'en sert à DEUX endroits qui ne se valent plus :
#
#     model_init_kwargs.setdefault("trust_remote_code", args.trust_remote_code)
#     ...
#     processing_class = AutoProcessor.from_pretrained(
#         get_config_model_id(model.config), trust_remote_code=args.trust_remote_code
#     )
#
# `setdefault` : la valeur que `base_quantization.build_model_init_kwargs`
# pose l'emporte pour le MODÈLE. Le processeur, lui, ne lit que
# `args.trust_remote_code` — donc `False` tant que la config ne le pose pas.
# La recette demanderait alors du code distant pour les poids et le
# refuserait pour le tokenizer : une incohérence qui ne se voit qu'au
# chargement, sur un job déjà parti.


def test_the_processor_gets_the_same_remote_code_permission_as_the_model():
    """Une seule intention, deux chemins : ils doivent dire la même chose.

    Le garde lit la permission RÉELLE que `build_model_init_kwargs` accorde au
    modèle (pas une constante recopiée) et exige que `SFTConfig` accorde la
    même — c'est la seule que verra `AutoProcessor`."""
    import types

    from scripts.training.base_quantization import build_model_init_kwargs

    for_the_model = build_model_init_kwargs(types.SimpleNamespace(), "bfloat16")[
        "trust_remote_code"
    ]

    config_block = _config_block()
    match = re.search(r"trust_remote_code=(?P<expr>[^,\n]+)", config_block)
    assert match, (
        "SFTConfig ne pose pas `trust_remote_code` : trl 1.12 le laisse à "
        f"False et charge le tokenizer sans, alors que le modèle est chargé "
        f"avec {for_the_model!r}."
    )
    for_the_processor = ast.literal_eval(match.group("expr").strip())
    assert for_the_processor == for_the_model, (
        f"le modèle est chargé avec trust_remote_code={for_the_model!r} et le "
        f"tokenizer avec {for_the_processor!r} : une seule intention, deux "
        "réponses."
    )


# --- La montée du LR doit avoir un sens dans les DEUX régimes -------------
#
# `warmup_ratio=0.1` a tué le run de fumée du 2026-09-01 : transformers 5.x a
# fondu l'argument dans `warmup_steps`, qui y est un `float` interprétant une
# valeur < 1 comme un ratio. La traduction n'est pas mécanique : un nombre de
# pas en dur n'a de sens que dans UN régime. 120 pas (les ~10 % d'une époque
# du run réel) contre `max_steps=5` en fumée, c'est un LR qui n'atteint jamais
# sa valeur de croisière — la répétition générale n'exercerait plus le même
# scheduler que le run qu'elle répète.


def _warmup_steps_for(total_steps: int) -> int:
    """Le nombre de pas de montée que transformers CALCULERA, pour un run de
    `total_steps` pas.

    On réimplémente `TrainingArguments.get_warmup_steps` de la pile ÉPINGLÉE
    (transformers 5.16.1) plutôt que d'appeler celle de `.venv` : la locale est
    en 4.57.6, où l'argument n'existe pas sous cette forme. La formule est
    citée dans le commentaire de la recette et dans job_stack.json."""
    import math

    config_block = _config_block()
    match = re.search(r"warmup_steps=(?P<expr>[^,\n]+)", config_block)
    assert match, (
        "aucun `warmup_steps` dans SFTConfig : sans montée, un LR de 2e-4 "
        "s'applique dès le premier pas sur un 27B en 4-bit."
    )
    # `literal_eval` et pas `eval` : la valeur attendue est un littéral
    # numérique, et un littéral n'a pas besoin d'un évaluateur qui exécute du
    # code. Une expression conditionnelle (`X if SMOKE else Y`) lèverait ici —
    # c'est voulu : le réglage doit valoir dans les deux régimes SANS se
    # dédoubler, sinon la fumée cesse de répéter le run réel.
    value = ast.literal_eval(match.group("expr").strip())
    return int(value) if value >= 1 else math.ceil(total_steps * value)


def test_the_recipe_does_not_pass_the_argument_the_pinned_stack_removed():
    """`warmup_ratio` n'existe plus dans transformers 5.x. Le `TypeError`
    tombe tôt — mais après le pull des 22,4 Go du checkpoint de départ, et
    seulement une fois le job lancé."""
    config_block = _config_block()
    assert "warmup_ratio" not in config_block, (
        "la recette repasse `warmup_ratio` : la pile épinglée le refuse "
        "(voir scripts/deploy/huggingface/job_stack.json)."
    )


def test_the_warmup_makes_sense_in_the_smoke_regime_too():
    """AU MOINS un pas de montée en fumée, et pas plus que le run entier.

    Les deux bornes attrapent les deux traductions naïves : un `warmup_steps`
    codé sur le run réel (120) dépasse `max_steps=5` et la fumée tournerait
    tout entière en montée ; un ratio tronqué à l'entier (`int(5 * 0.1) = 0`)
    supprimerait la montée du seul régime qui la répète."""
    smoke_max_steps = _smoke_value(
        re.search(r"max_steps=(?P<expr>[^,\n]+)", _config_block()).group("expr")
    )
    warmup = _warmup_steps_for(smoke_max_steps)
    assert warmup >= 1, (
        f"la fumée ne monte sur aucun pas (warmup={warmup} pour "
        f"max_steps={smoke_max_steps}) : elle n'exerce plus le scheduler du "
        "run réel."
    )
    assert warmup <= smoke_max_steps, (
        f"la fumée passerait ses {smoke_max_steps} pas en montée "
        f"(warmup={warmup}) : le LR n'atteint jamais sa valeur de croisière, "
        "et la répétition générale ne répète plus le run de 25 h."
    )


def test_the_warmup_still_covers_a_real_run():
    """Et sur le run réel — ~1200 pas d'optimiseur pour une époque au lot
    effectif de 32 — la montée doit rester une vraie montée, pas un pas
    symbolique hérité d'un réglage de fumée."""
    warmup = _warmup_steps_for(1200)
    assert warmup >= 10, (
        f"seulement {warmup} pas de montée sur un run de ~1200 : un LR de "
        "2e-4 appliqué presque immédiatement sur un 27B en 4-bit."
    )


# --- Publier APRES le garde, et imprimer ce que le garde a vu --------------
#
# Le commentaire du script pretendait que le garde NaN empeche un adaptateur
# divergent d'atteindre le Hub. Deux chemins le contredisaient, tous deux dans
# `transformers` :
#   - `hub_strategy="every_save"` publie a chaque checkpoint (pas 250, 500,
#     750), des heures avant que le garde ne tourne ;
#   - `Trainer.save_model()` appele par l'utilisateur (`_internal_call=False`)
#     publie AUSSI, immediatement, quand `args.push_to_hub` est vrai -- et le
#     script appelle `save_model()` juste avant le garde.
# La seule forme qui tienne la promesse : `push_to_hub=False` dans la config,
# et un `trainer.push_to_hub()` explicite APRES le verdict.


def _value(expr: str, smoke: bool):
    return eval(expr.strip(), {"__builtins__": {}}, {"SMOKE": smoke})  # noqa: S307


def test_the_trainers_automatic_publication_targets_the_quarantine():
    """RONDE 4 (2026-08-27) -- ce garde disait le contraire, et il avait
    raison tant que l'entrainement tournait sur une VM louee.

    Il exigeait `push_to_hub=False` : avec `True`, transformers publie a chaque
    checkpoint ET dans le `save_model()` qui precede le garde de sante, donc un
    adaptateur divergent atteignait le Hub. Sur Hugging Face Jobs, dont
    l'environnement est EPHEMERE, cette meme regle transforme tout crash en
    perte totale du run -- rien ne survit a la fin du job.

    L'invariant qui remplace celui-la n'est pas « on ne publie pas », c'est
    « ce qui part avant le verdict ne va PAS dans le depot canonique ». Il est
    mesure en executant le bloc de config (les kwargs REELS, pas une chaine) :
    voir tests/mlops/test_quarantine_promotion.py, qui couvre aussi
    hub_strategy et hub_always_push."""
    config_block = _config_block()
    destination = re.search(r"hub_model_id=(?P<expr>[^,\n]+)", config_block)
    assert destination, "hub_model_id a disparu de la config"
    assert destination.group("expr").strip() != "HUB_MODEL_ID", (
        "la publication automatique de transformers vise le depot CANONIQUE. "
        "Elle a lieu a chaque checkpoint et dans le save_model() qui precede "
        "le garde de sante : le depot canonique serait atteint sans GO."
    )
    assert "QUARANTINE" in destination.group("expr")


def test_the_only_publication_happens_after_the_sanity_verdict():
    tail = PUBLICATION_TAIL
    scan = tail.index("scan_adapter(")
    refusal = tail.index("raise SystemExit")
    push = tail.index("trainer.push_to_hub()")
    assert scan < refusal < push, (
        "la publication ne suit pas le verdict du garde : l'ordre reel est "
        f"scan={scan} refus={refusal} push={push}."
    )


def _transformers_trainer_source() -> str | None:
    """La source de `transformers/trainer.py`, sans importer transformers.

    Le chemin etait code au layout Windows (`sys.prefix/Lib/site-packages`) :
    sur Linux -- la CI -- le fichier n'etait jamais trouve et le test se
    `skip`ait EN SILENCE. Or c'est le fait qui fonde tout le point 5 (pourquoi
    `push_to_hub` doit rester faux dans la config). Un garde qui se saute
    lui-meme sur la moitie des machines ne garde rien.

    `sysconfig` donne les vrais repertoires de la plateforme ; le glob couvre
    les venv exotiques. `find_spec` n'EXECUTE pas le module -- il ne fait que
    demander aux finders ou il se trouve.
    """
    candidates = [
        pathlib.Path(sysconfig.get_paths()[key]) / "transformers" / "trainer.py"
        for key in ("purelib", "platlib")
    ]
    candidates += list(
        pathlib.Path(sys.prefix).glob("**/site-packages/transformers/trainer.py")
    )
    for candidate in candidates:
        if candidate.is_file():
            return candidate.read_text(encoding="utf-8", errors="replace")
    return None


def test_transformers_still_publishes_from_an_explicit_save_model():
    """Le FAIT sur lequel repose le test precedent, lu dans la source
    installee (sans importer transformers). S'il cesse d'etre vrai, le
    commentaire du script doit etre relu, pas conserve tel quel."""
    source = _transformers_trainer_source()
    if source is None:
        import importlib.util

        import pytest

        installed = importlib.util.find_spec("transformers") is not None
        assert not installed, (
            "transformers EST installe mais ce test ne trouve pas sa source : "
            "le garde se sauterait lui-meme alors qu'il a de quoi mesurer. "
            f"Cherche dans {sysconfig.get_paths()['purelib']} et "
            f"{sys.prefix}/**/site-packages."
        )
        pytest.skip("transformers n'est pas installe dans cet environnement")
    assert "if self.args.push_to_hub and not _internal_call:" in source
    assert "self._push_from_checkpoint(output_dir)" in source


def test_the_transformers_fact_check_is_not_silently_skipped():
    """Si transformers est installe, le fait DOIT etre mesure. Le chemin code
    au layout Windows faisait passer ce garde en `skip` muet sur la CI Linux,
    et le point 5 reposait alors sur rien."""
    import importlib.util

    import pytest

    if importlib.util.find_spec("transformers") is None:
        pytest.skip("transformers n'est pas installe dans cet environnement")
    assert _transformers_trainer_source() is not None


def test_the_lookup_survives_a_posix_layout(tmp_path, monkeypatch):
    """Preuve de la portabilite sans Linux sous la main : on fabrique un venv
    au layout POSIX et on constate que l'ancienne expression (`sys.prefix /
    "Lib" / "site-packages"`) ne le trouve pas, alors que la nouvelle si."""
    site = tmp_path / "lib" / "python3.12" / "site-packages" / "transformers"
    site.mkdir(parents=True)
    (site / "trainer.py").write_text("SENTINELLE", encoding="utf-8")

    monkeypatch.setattr(sys, "prefix", str(tmp_path))
    monkeypatch.setattr(
        sysconfig,
        "get_paths",
        lambda *a, **k: {"purelib": str(site.parent), "platlib": str(site.parent)},
    )

    ancienne = tmp_path / "Lib" / "site-packages" / "transformers" / "trainer.py"
    assert (
        not ancienne.is_file()
    ), "le layout de test n'est pas POSIX : la demonstration ne prouve rien"
    assert _transformers_trainer_source() == "SENTINELLE"


def test_the_sanity_report_is_printed_whatever_the_verdict():
    """Le garde ne rendait que `sanity["sane"]` : tenseurs nommes, comptes et
    avertissements mouraient dans le seul chemin qui compte -- le log d'un run
    paye 25 h."""
    tail = PUBLICATION_TAIL
    assert "format_report" in tail, (
        "le rapport du garde n'est jamais formate : le diagnostic (tenseurs "
        "nommes, comptes, avertissements) n'atteint aucun log."
    )
    scan = tail.index("scan_adapter(")
    printed = tail.index("format_report(")
    refusal = tail.index("raise SystemExit")
    assert scan < printed < refusal, (
        "le rapport doit etre imprime avant le refus, donc dans les DEUX cas "
        "(succes comme echec)."
    )
    assert "print(" in tail[printed - 40 : printed], "le rapport n'est pas imprime"


def test_the_training_refuses_an_adapter_that_learned_nothing():
    """Apres entrainement, TOUS les `lora_B` nuls veut dire « rien appris » :
    B x A vaut zero partout, la sortie est celle de la base. L'adaptateur se
    convertit, se charge et repond -- la barriere d'evaluation le verrait
    identique au stock, et rien d'autre en aval ne le signalerait.

    Le garde doit donc lire le fait ET le lire en mode « entraine » : sur un
    adaptateur fraichement initialise, des `lora_B` nuls sont l'etat NORMAL de
    PEFT, et les refuser serait un faux positif."""
    tail = PUBLICATION_TAIL
    assert "all_lora_b_zero" in tail, (
        "le script ne lit pas si l'adaptateur a appris quelque chose : un "
        "adaptateur inerte serait publie, converti et servi."
    )
    assert "trained=True" in tail, (
        "le rapport est formate en mode « pas encore entraine » : il dirait "
        "AVERTISSEMENT la ou il doit dire ADAPTATEUR INERTE."
    )
    inert = tail.index("all_lora_b_zero")
    push = tail.index("trainer.push_to_hub()")
    assert inert < push, "le controle d'inertie arrive apres la publication"


# --- La spec doit decrire la recette REELLE -------------------------------
#
# La spec annoncait « QLoRA via Unsloth » et en tirait ses deux chiffres
# structurants : le plancher de 24 Go (« 40 Go laisse de la marge ») et
# l'estimation 15-25 h / 20-50 $. Le script n'utilise PAS Unsloth -- c'est du
# TRL + PEFT + bitsandbytes nu, choix assume et documente dans le plan. Une
# spec qui decrit une autre pile fait planifier sur des chiffres qui ne sont
# pas ceux de la pile qu'on va payer.

HUB_REPO_NAME = "MissawB/otaku-qwen38-27b-adapter"

SPEC_PATH = REPO_ROOT / "docs" / "specs" / "2026-08-26-otaku-finetune-qwen38-design.md"


def test_the_spec_names_the_recipe_the_script_actually_implements():
    spec = SPEC_PATH.read_text(encoding="utf-8")
    assert "from trl import SFTConfig, SFTTrainer" in SCRIPT
    # Le nom `unsloth/...` apparait dans le docstring comme DEPOT HF de la base
    # d'un vieil adaptateur : c'est l'IMPORT qui dit la pile, pas une chaine.
    assert not re.search(
        r"^\s*(import|from)\s+unsloth", SCRIPT, re.MULTILINE
    ), "le script s'est mis a Unsloth"
    # La spec peut encore NOMMER Unsloth, mais seulement dans une note de
    # correction (bloc `>`) qui explique pourquoi ce n'est PAS la pile. Toute
    # mention en texte courant est une prescription.
    prescriptions = [
        line
        for line in spec.splitlines()
        if "unsloth" in line.lower() and not line.lstrip().startswith(">")
    ]
    assert not prescriptions, (
        "la spec prescrit toujours Unsloth en texte courant alors que la "
        f"recette est TRL : {prescriptions}"
    )
    assert re.search(
        r"\bTRL\b", spec
    ), "la spec ne nomme pas la pile reellement utilisee"


def _spec_callout(title: str) -> str:
    """L'encadré `>` dont la première ligne porte `title`, aplati.

    Aplati parce qu'une phrase coupée en deux lignes ne doit pas faire passer
    un garde pour une absence."""
    spec = SPEC_PATH.read_text(encoding="utf-8")
    lines = spec.splitlines()
    for index, line in enumerate(lines):
        if line.lstrip().startswith(">") and title in line:
            block = []
            while index < len(lines) and lines[index].lstrip().startswith(">"):
                block.append(lines[index].lstrip().lstrip(">").strip())
                index += 1
            return " ".join(" ".join(block).split())
    raise AssertionError(f"aucun encadré « {title} » dans {SPEC_PATH.name}")


PLAN_PATH = REPO_ROOT / "docs" / "plans" / "2026-08-26-otaku-finetune-qwen38.md"


def test_the_plan_marks_the_superseded_recipe_before_prescribing_it():
    """Le plan prescrit la recette ligne a ligne, garde compris. Sa note
    « superseded » etait posee sur le Step 2 (le code) alors que le Step 1 (le
    garde) prescrit lui aussi la forme perimee, PLUS HAUT dans le meme Task :
    un rejoueur du plan reecrivait le garde d'origine sans jamais croiser la
    note. Elle doit donc preceder TOUTE occurrence, pas seulement la
    derniere."""
    plan = PLAN_PATH.read_text(encoding="utf-8")
    task = plan[plan.index("### Task 2:") : plan.index("### Task 3:")]

    prescriptions = [
        match.start()
        for match in re.finditer(r'BASE_MODEL = os\.getenv\(\s*"BASE_MODEL"', task)
    ]
    assert prescriptions, (
        "le Task 2 ne prescrit plus l'ancienne forme : cette garde peut etre "
        "retiree."
    )
    assert "Superseded" in task, "la note de correction a disparu du Task 2"
    note = task.index("Superseded")
    assert note < min(prescriptions), (
        "la note « superseded » arrive APRES une prescription de la forme "
        "perimee : un rejoueur du plan la reecrit avant de la lire."
    )


def test_the_spec_does_not_still_call_the_prequantized_start_unapplied():
    """L'encadré disait « Non appliqué à ce jour », et donnait pour raison que
    l'interaction avec le `BitsAndBytesConfig` demandait ses propres tests. Elle
    les a. Une spec qui dit encore « non appliqué » fait replanifier un travail
    déjà fait — et fait douter de ce que le script fait vraiment."""
    callout = _spec_callout("Point de départ")

    assert (
        "non appliqué" not in callout.lower()
    ), "la spec décrit encore le point de départ pré-quantifié comme à faire"


def test_the_spec_names_the_starting_point_the_script_actually_loads():
    """Pas « un checkpoint 4-bit » : CELUI que la recette charge. Sinon la spec
    et le script peuvent diverger sans que rien ne le dise."""
    callout = _spec_callout("Point de départ")

    assert (
        _training_base_default() in callout
    ), f"la spec ne nomme pas le point de départ réel ({_training_base_default()})"
    assert "22,4 Go" in callout, "la taille réelle du téléchargement n'y est pas"


def test_the_spec_records_why_no_bitsandbytes_config_is_passed():
    """Le fait est contre-intuitif — ni erreur ni fusion, un écrasement
    silencieux — et c'est lui qui justifie la forme de `model_init_kwargs`.
    Non écrit, il sera « corrigé » par le prochain lecteur qui trouvera
    suspecte l'absence de config de quantification."""
    callout = _spec_callout("Point de départ")

    assert "BitsAndBytesConfig" in callout
    assert "ignor" in callout.lower(), (
        "la spec ne dit pas ce que transformers FAIT du config passé : sans "
        "ça, l'absence de BitsAndBytesConfig se lit comme un oubli."
    )


def test_the_spec_says_the_gguf_path_keeps_the_full_weights_config():
    """`convert_lora_to_gguf.py` lit la config du dépôt `--base`. Rien n'a
    prouvé qu'il accepte une config bnb-4bit : ce chemin reste sur les poids
    pleins, et ce n'est pas un oubli."""
    callout = _spec_callout("Point de départ")

    assert "convert_lora_to_gguf" in callout, (
        "la spec ne dit pas que le chemin d'export garde la config de poids "
        "pleins : quelqu'un alignera les deux dépôts en croyant corriger une "
        "incohérence."
    )


def test_the_spec_carries_the_measured_duration_not_the_unsloth_estimate():
    """« 15 à 25 h » venait du gain de vitesse d'Unsloth, sur une pile que la
    recette n'utilise pas ; la spec le marquait « non re-dérivé » et renvoyait
    la mesure à plus tard. Elle est faite : le run de fumée du 2026-09-03 sur
    `l40sx1` a rendu 526,9 s pour 5 pas, soit ~111 s/pas, donc ~38 h pour les
    ~1 230 pas d'une époque. Une spec qui garde le chiffre d'une autre pile
    fait budgéter un run qui n'existe pas."""
    callout = _spec_callout("Durée et coût")

    assert "35 h" in callout, "la durée mesurée n'y est pas"
    assert (
        "non re-dérivé" not in callout.lower()
    ), "la spec renvoie encore la mesure à plus tard alors qu'elle est faite"
    # L'ancienne estimation a le droit de RESTER CITÉE -- c'est l'histoire du
    # chiffre, et l'interdire ferait rougir une spec correcte (le défaut exact
    # que verify_job_stack.py a eu le 2026-09-02). Ce qui est interdit, c'est
    # qu'elle soit encore la CLAIM : la mesure doit être annoncée avant.
    if "15 à 25 h" in callout:
        assert callout.lower().index("mesur") < callout.index("15 à 25 h"), (
            "la spec ouvre encore sur l'estimation Unsloth : elle ne peut y "
            "figurer qu'après la mesure, comme le chiffre qu'elle remplace."
        )


def test_the_spec_says_where_the_duration_comes_from_and_what_it_owes():
    """Un chiffre sans provenance ne se re-vérifie pas, et un chiffre sans
    réserve se lit comme une garantie. Celui-ci est une EXTRAPOLATION de cinq
    pas — et les premiers pas portent la compilation des noyaux, donc le
    régime établi est probablement plus rapide. Les deux doivent être écrits,
    sinon quelqu'un traitera ~38 h comme un plancher."""
    callout = _spec_callout("Durée et coût")

    assert "102 s" in callout, "le débit mesuré, d'où tout le reste dérive"
    assert "l40sx1" in callout.lower(), "la carte sur laquelle il a été mesuré"
    assert "7 h 18" in callout, (
        "la spec ne dit pas d'OÙ vient le débit : ~102 s/pas a été relevé sur "
        "le run RÉEL du 2026-09-03, qui a tourné 7 h 18 avant de mourir. Sans "
        "cette provenance, on ne peut pas savoir qu'il vaut mieux que "
        "l'extrapolation de cinq pas qu'il remplace."
    )
    assert "épreuve" in callout.lower() or "cinquième" in callout.lower(), (
        "la spec ne dit pas quelle fraction du parcours a réellement été "
        "mesurée : ~35 h se lirait comme un chiffre observé de bout en bout."
    )


def test_the_spec_does_not_keep_vram_numbers_from_another_stack():
    """Le KV mesure sur L4 a num_ctx 4096 est de 256 Mio. La spec en annoncait
    1,0 Gio -- quatre fois trop -- et batissait son budget dessus."""
    spec = SPEC_PATH.read_text(encoding="utf-8")
    assert (
        "256 Mio" in spec or "256 MiB" in spec
    ), "le budget VRAM de la spec ne porte pas la valeur mesuree du KV"
    assert not re.search(
        r"1,0 de KV", spec
    ), "la spec garde le chiffre de KV non mesure (1,0 GiB)"


# --- Le garde, EXECUTE, pas relu ------------------------------------------
#
# Ronde de correction 1 (2026-08-27). Les deux gardes ci-dessus n'asseraient
# qu'un ordre de chaines dans le source. Deux mutations les traversaient sans
# rougir, sur une suite de 385 tests :
#
#   - deplacer `print(format_report(...))` DANS la branche
#     `if not sanity["sane"]:` -- c'est-a-dire restaurer « rapport imprime
#     seulement en cas d'echec », la panne exacte du point 7 ;
#   - ecrire `if False and sanity["all_lora_b_zero"]:` -- la chaine cherchee
#     reste presente, et un adaptateur inerte part sur le Hub.
#
# Un test qui cherche une chaine ne peut pas voir ca. Ceux qui suivent
# EXECUTENT la queue du script (tout ce qui suit `trainer.train()`) avec des
# doublures pour `trainer`, `config`, `trackio` et le module frere
# `check_adapter_sane`, et observent ce qui arrive VRAIMENT : le rapport
# est-il imprime, la publication a-t-elle lieu.


def _sanity(sane: bool = True, all_lora_b_zero: bool = False) -> dict:
    """Un retour de `scan_adapter()` de la forme reelle (cf. son docstring)."""
    return {
        "path": "fake-adapter-dir/adapter_model.safetensors",
        "tensor_count": 4,
        "nan_tensors": (
            [] if sane else [("layers.7.self_attn.q_proj.lora_A.weight", 8, 16)]
        ),
        "inf_tensors": [],
        "zero_tensors": [],
        "lora_b_count": 2,
        "lora_b_zero_count": 2 if all_lora_b_zero else 0,
        "all_lora_b_zero": all_lora_b_zero,
        "sane": sane,
    }


REPORT_MARKER = "== RAPPORT DU GARDE =="


def _faithful_trackio(events: list):
    """Une doublure de `trackio` qui REFUSE ce que le vrai refuse.

    L'ancienne doublure etait un `lambda: events.append(...)` : elle rendait
    `finish()` idempotent et sans consequence. Le script pouvait donc appeler
    `trackio.finish()` sans run ouvert, la suite locale restait verte, et le
    run de fumee du 2026-09-03 est mort dessus sur la vraie plateforme :

        RuntimeError: Call trackio.init() before trackio.finish().

    Une doublure plus permissive que la chose doublee ne mesure pas la chose
    doublee. Celle-ci suit trackio 0.37.0 verbatim (`trackio/__init__.py`,
    tag trackio@0.37.0) : `finish()` lit `context_vars.current_run`, et leve
    si personne n'a appele `init()`. Le script, lui, n'appelle jamais
    `init()` -- c'est le callback de transformers qui le fait."""

    def finish():
        events.append(("trackio.finish", None))
        raise RuntimeError("Call trackio.init() before trackio.finish().")

    def init(*args, **kwargs):
        events.append(("trackio.init", None))

    return types.SimpleNamespace(finish=finish, init=init)


def _execute_guard_tail(sanity: dict, smoke: bool = False, rehearsal: bool = False):
    """Execute tout ce qui suit `trainer.train()` dans le script.

    Rend `(events, printed, systemexit_ou_None)`. `events` est la trace des
    appels reellement passes aux doublures : c'est la seule facon de constater
    qu'une publication a eu lieu ou non."""
    tail = PUBLICATION_TAIL

    events: list[tuple[str, object]] = []
    printed: list[str] = []

    fake_guard = types.ModuleType("check_adapter_sane")
    fake_guard.scan_adapter = lambda path, **kwargs: sanity

    def _format_report(result, trained=False):
        events.append(("format_report", trained))
        return REPORT_MARKER

    fake_guard.format_report = _format_report

    namespace = {
        "trainer": types.SimpleNamespace(
            save_model=lambda: events.append(("save_model", None)),
            push_to_hub=lambda: events.append(("push_to_hub", None)),
        ),
        "config": types.SimpleNamespace(output_dir="fake-adapter-dir"),
        "SMOKE": smoke,
        # La queue porte une branche `if REHEARSAL:` qui imprime le rapport
        # de repetition puis sort. Par defaut on execute le RUN REEL.
        "REHEARSAL": rehearsal,
        "REAL_SAVE_STEPS": 50,
        "rehearsal_records": [{"step": 1, "seconds": 30.0, "bytes": 1024}],
        "format_rehearsal_report": lambda **kw: "== RAPPORT DE REPETITION ==",
        "HUB_MODEL_ID": "MissawB/fake-adapter",
        # Depuis la quarantaine (2026-08-27) : la queue repose la carte du
        # depot apres chaque publication, parce que `create_model_card()`
        # l'ecrase. Voir tests/mlops/test_quarantine_promotion.py.
        "QUARANTINE_REPO": "MissawB/fake-adapter-quarantine",
        "hf_api": types.SimpleNamespace(
            create_repo=lambda repo_id, **kw: events.append(("create_repo", repo_id)),
            upload_file=lambda **kw: events.append(("upload_file", kw.get("repo_id"))),
            list_repo_files=lambda repo_id, **kw: events.append(
                ("list_repo_files", repo_id)
            )
            or ["last-checkpoint/adapter_model.safetensors"],
        ),
        "publish_quarantine_readme": lambda api, canonical, quarantine: events.append(
            ("readme", quarantine)
        ),
        "os": os,
        "trackio": _faithful_trackio(events),
        # Shadow du builtin : la sortie du script est ce qu'on mesure.
        "print": lambda *args, **kwargs: printed.append(" ".join(str(a) for a in args)),
    }

    previous = sys.modules.get("check_adapter_sane")
    sys.modules["check_adapter_sane"] = fake_guard
    raised = None
    try:
        exec(compile(tail, "<train_tail>", "exec"), namespace)  # noqa: S102
    except SystemExit as exc:
        raised = exc
    finally:
        # Ne PAS laisser la doublure derriere soi : les autres fichiers de test
        # importent le vrai module.
        if previous is None:
            sys.modules.pop("check_adapter_sane", None)
        else:
            sys.modules["check_adapter_sane"] = previous
    return events, printed, raised


def test_the_harness_sees_a_publication_when_there_is_one():
    """Controle d'anti-vacuite. Sans lui, les deux tests « rien n'est publie »
    ci-dessous passeraient meme si la doublure n'observait jamais rien."""
    events, printed, raised = _execute_guard_tail(_sanity())

    assert raised is None
    assert ("push_to_hub", None) in events, (
        "la doublure ne voit pas la publication : tout ce fichier mesurerait "
        "du vide."
    )
    assert ("save_model", None) in events


def test_the_tail_does_not_close_the_trackio_run_itself():
    """Fil-piege : la queue du script ne doit pas ressusciter trackio.

    Historique, en deux temps. Le run de fumee du 2026-09-03 est mort a sa
    derniere ligne sur le `trackio.finish()` du script : le cycle appartenait
    au `TrackioCallback` de transformers, qui ouvre et ferme le run tout seul.
    Puis le run REEL du meme jour est mort a 7 h 18 DANS trackio, sur sa
    synchronisation periodique vers un espace statique
    (`ArrowNotImplementedError` : la `LoraConfig` de PEFT porte un
    `rank_pattern` vide que pyarrow ne sait pas ecrire en Parquet).

    trackio est donc parti entierement -- `report_to="none"`, plus de pin.
    Ce test reste parce que la doublure du harnais, elle, est restee : elle
    leve comme le vrai trackio, donc toute resurrection dans la queue rougit
    ici. Le garde de coherence complet (code, pins, manifeste) vit dans
    tests/deploy/test_hf_job_stack_pinning.py."""
    events, _printed, raised = _execute_guard_tail(_sanity())

    assert raised is None
    assert ("trackio.finish", None) not in events, (
        "la queue du script ferme le run trackio elle-meme. Le callback de "
        "transformers l'a deja ferme : trackio leve `Call trackio.init() "
        "before trackio.finish().` et le job sort en erreur apres un "
        "entrainement reussi."
    )


def test_the_tail_reaches_its_last_line_after_a_healthy_run():
    """Anti-vacuite du test ci-dessus, et mesure de ce que l'exception
    coutait vraiment : la derniere ligne du script nomme le depot de
    quarantaine et le chemin de promotion. C'est la seule trace qui survit a
    la machine louee, et elle mourait avec le `trackio.finish()`."""
    _events, printed, raised = _execute_guard_tail(_sanity())

    assert raised is None
    assert any("QUARANTAINE" in line for line in printed), (
        "la queue n'atteint plus sa derniere ligne : le log du run ne dit "
        f"plus ou est l'adaptateur. Imprime : {printed}"
    )


def test_the_report_is_printed_on_a_HEALTHY_adapter():
    """Mutation tuee : `print(format_report(...))` deplace dans la branche
    d'echec. Sur un adaptateur sain, le diagnostic disparaissait du log du run
    -- souvent la seule trace qui survit a la machine louee."""
    _events, printed, raised = _execute_guard_tail(_sanity())

    assert raised is None
    assert any(REPORT_MARKER in line for line in printed), (
        "le rapport du garde n'est PAS imprime quand l'adaptateur est sain : "
        "l'impression est redevenue conditionnelle.\n"
        f"sortie reelle = {printed}"
    )


def test_the_report_is_printed_on_a_REJECTED_adapter_too():
    _events, printed, raised = _execute_guard_tail(_sanity(sane=False))

    assert isinstance(raised, SystemExit)
    assert any(REPORT_MARKER in line for line in printed)


def test_the_report_is_formatted_in_trained_mode():
    """`trained=False` dirait AVERTISSEMENT la ou il faut lire ADAPTATEUR
    INERTE."""
    events, _printed, _raised = _execute_guard_tail(_sanity())
    assert ("format_report", True) in events


def test_a_NaN_adapter_is_never_published():
    events, _printed, raised = _execute_guard_tail(_sanity(sane=False))

    assert isinstance(raised, SystemExit)
    assert ("push_to_hub", None) not in events


def test_an_INERT_adapter_is_never_published():
    """Mutation tuee : `if False and sanity["all_lora_b_zero"]:` conserve la
    chaine cherchee par l'ancien garde et laisse partir sur le Hub un
    adaptateur qui n'a rien appris."""
    events, _printed, raised = _execute_guard_tail(_sanity(all_lora_b_zero=True))

    assert isinstance(raised, SystemExit), (
        "un adaptateur inerte (tous les lora_B nuls apres entrainement) ne "
        "fait pas echouer le script."
    )
    assert (
        "push_to_hub",
        None,
    ) not in events, "un adaptateur qui n'a RIEN APPRIS a ete publie sur le Hub."
    assert "inerte" in str(raised).lower()


def test_the_adapter_is_written_to_disk_before_any_verdict():
    """Meme sur un adaptateur refuse : 25 h payees ne doivent pas disparaitre
    avec la machine louee."""
    for sanity in (_sanity(sane=False), _sanity(all_lora_b_zero=True)):
        events, _printed, _raised = _execute_guard_tail(sanity)
        assert events[0] == ("save_model", None)


def test_the_smoke_run_publishes_nothing():
    events, _printed, raised = _execute_guard_tail(_sanity(), smoke=True)

    assert raised is None
    assert ("push_to_hub", None) not in events
    assert ("save_model", None) in events


# --- Ce que la barrière protège, et où le dire -----------------------------
#
# Ronde 2 (2026-08-27) : `trainer.push_to_hub()` envoyait l'adaptateur PEFT
# vers `MissawB/otaku-qwen38-27b-adapter` à la fin de l'entraînement, donc
# AVANT toute barrière comportementale et dans le même dépôt que le GGUF
# publié plus tard sous condition de GO. La limite était documentée, faute de
# mieux.
#
# Ronde 4 (2026-08-27) : elle ne l'est plus, elle est corrigée. Le dépôt
# canonique n'est atteint que par l'export, après un GO — mesuré en exécutant
# l'export sous doublures (tests/mlops/test_quarantine_promotion.py). Ce qui
# reste à garder ici, c'est que les DEUX dépôts soient nommés là où on les
# lit : un lecteur qui tombe sur la quarantaine sans savoir ce qu'elle est
# refait l'erreur de juillet.


def _script_docstring() -> str:
    start = SCRIPT.index('"""')
    return SCRIPT[start : SCRIPT.index('"""', start + 3)]


def test_the_script_says_which_repo_it_can_and_cannot_reach():
    # Aplati : la limite est un paragraphe, et un retour a la ligne au milieu
    # d'une phrase ne doit pas faire passer le garde pour une absence.
    flat = " ".join(_script_docstring().split())
    assert HUB_REPO_NAME in flat, "le docstring ne nomme pas le depot canonique"
    assert re.search(r"quarantaine", flat, re.IGNORECASE), (
        "le docstring ne dit pas ou vont les checkpoints : quelqu'un lira le "
        "depot de quarantaine comme un artefact valide."
    )
    assert re.search(r"NE L'ECRIT\s+JAMAIS|jamais", flat), (
        "le docstring ne dit pas que ce script n'ecrit jamais le depot " "canonique."
    )


def test_the_spec_says_it_too():
    spec = SPEC_PATH.read_text(encoding="utf-8")
    section = " ".join(spec[spec.index("### 3. Export et publication") :].split())
    assert HUB_REPO_NAME in section
    assert "artefact valid" in section, (
        "la spec laisse croire que tout ce qui est sur le Hub a passe la " "barriere."
    )


def test_the_export_no_go_message_names_both_repos():
    """« Rien n'a ete publie » etait faux tant que l'entrainement poussait sur
    le depot canonique. C'est vrai maintenant -- mais le message doit encore
    dire OU se trouve l'artefact, sans quoi personne ne le retrouve."""
    export = (REPO_ROOT / "scripts" / "training" / "export_otaku_adapter.sh").read_text(
        encoding="utf-8"
    )
    no_go = export[export.index("NO-GO") :]
    assert "QUARANTINE_REPO" in no_go, (
        "le message de NO-GO ne dit pas ou l'artefact se trouve (en "
        "quarantaine) : il devient introuvable."
    )
    assert (
        "$REPO" in no_go
    ), "le message de NO-GO ne nomme pas le depot canonique reste intact."


def test_the_fake_sanity_matches_what_scan_adapter_really_returns(tmp_path):
    """`_sanity()` recopie a la main les cles de `scan_adapter()`. Rien ne
    liait les deux : renommer une cle dans check_adapter_sane.py laissait
    toute cette suite verte -- la doublure aurait continue de repondre a
    l'ancien nom, et le run paye aurait plante sur un KeyError apres 25 h.

    On appelle donc le VRAI scanner, sur un vrai fichier safetensors fabrique
    a la volee (aucun binaire committe), et on compare les contrats."""
    import torch
    from safetensors.torch import save_file

    from scripts.training.check_adapter_sane import scan_adapter

    adapter_dir = tmp_path / "adapter"
    adapter_dir.mkdir()
    save_file(
        {
            "layers.0.self_attn.q_proj.lora_A.weight": torch.randn(4, 8),
            "layers.0.self_attn.q_proj.lora_B.weight": torch.randn(8, 4),
        },
        str(adapter_dir / "adapter_model.safetensors"),
    )

    real = scan_adapter(adapter_dir)
    fake = _sanity()

    assert set(fake) == set(real), (
        "la doublure de scan_adapter() ne repond plus au meme contrat que la "
        "vraie fonction.\n"
        f"en trop dans la doublure : {sorted(set(fake) - set(real))}\n"
        f"manquantes            : {sorted(set(real) - set(fake))}"
    )
    # Les cles que la queue du script LIT reellement doivent avoir le meme
    # type des deux cotes : un bool devenu liste passerait le test de cles.
    for key in ("sane", "all_lora_b_zero"):
        assert isinstance(real[key], bool)
        assert isinstance(fake[key], bool)
    for key in ("nan_tensors", "inf_tensors"):
        assert isinstance(real[key], list)
        assert isinstance(fake[key], list)
    assert isinstance(real["lora_b_count"], int)
    assert isinstance(fake["lora_b_count"], int)


def test_the_rehearsal_tail_emits_its_report_and_stops_there():
    """L'instrument est-il BRANCHE ? Un rapport parfait qui n'est jamais
    imprime ne mesure rien -- et c'est la forme d'echec la plus discrete d'une
    repetition : elle tournerait, elle couterait, et elle ne dirait rien.

    Elle s'arrete la, aussi : la ligne finale du run reel nomme la promotion
    vers le depot canonique, et une repetition de deux pas n'a rien a promouvoir.
    """
    events, printed, raised = _execute_guard_tail(_sanity(), rehearsal=True)

    assert any("RAPPORT DE REPETITION" in line for line in printed), (
        "la queue n'imprime pas le rapport de repetition : la mesure est "
        f"perdue. Imprime : {printed}"
    )
    assert isinstance(raised, SystemExit) and raised.code == 0
    assert not any("Promotion vers" in line for line in printed), (
        "la repetition affiche le message de fin d'un vrai entrainement : "
        "deux pas n'ont rien a promouvoir."
    )


def test_the_real_run_never_emits_a_rehearsal_report():
    """Le pendant : hors repetition, l'instrument reste hors du chemin de
    35 h. On ne met pas un `list_repo_files` de plus dans un run paye."""
    _events, printed, raised = _execute_guard_tail(_sanity())

    assert raised is None
    assert not any("RAPPORT DE REPETITION" in line for line in printed)


# --- L'instrument est-il BRANCHE au trainer ? -----------------------------
#
# Trouve par mutation : decrocher la sonde
# (`if REHEARSAL: trainer.add_callback(...)` -> `if False:`) laissait la suite
# ENTIEREMENT verte. La repetition serait partie, aurait paye le chargement du
# modele, pousse ses checkpoints -- et n'aurait chronometre RIEN. Le rapport
# aurait dit « AUCUNE sauvegarde », mais seulement une fois le job paye.
#
# Ce bloc-ci vit AVANT `trainer.train()`, donc hors de la queue que les autres
# harnais executent. Il lui faut son propre banc.


def _execute_probe_hook(rehearsal: bool):
    """Execute la tranche qui accroche les callbacks, avec un trainer double.

    La tranche s'arrete au `try:` qui enveloppe `trainer.train()` : elle
    decoupait sur `trainer.train()` lui-meme, ce qui laisse desormais un `try:`
    sans corps -- une SyntaxError qui ferait rougir ces deux tests pour une
    raison qui n'a rien a voir avec ce qu'ils mesurent.
    """
    start = SCRIPT.index("rehearsal_records = []")
    block = SCRIPT[start : SCRIPT.index("\ntry:\n", start)]

    added = []
    namespace = {
        "REHEARSAL": rehearsal,
        "trainer": types.SimpleNamespace(add_callback=lambda cb: added.append(cb)),
        "config": types.SimpleNamespace(output_dir="fake-adapter-dir"),
        "build_probe": lambda output_dir, records, **kw: ("sonde", output_dir, records),
        "build_divergence_guard": lambda *a, **kw: ("garde-divergence",),
    }
    exec(compile(block, "<probe-hook>", "exec"), namespace)  # noqa: S102
    return added, namespace["rehearsal_records"]


def test_the_rehearsal_actually_hooks_its_probe_to_the_trainer():
    """Sans cette accroche, la repetition ne mesure rien et ne le dit qu'a la
    fin d'un job deja paye."""
    added, records = _execute_probe_hook(rehearsal=True)

    probes = [cb for cb in added if cb[0] == "sonde"]
    assert len(probes) == 1, "la sonde de repetition n'est pas accrochee au trainer"
    _name, output_dir, given_records = probes[0]
    assert output_dir == "fake-adapter-dir", (
        "la sonde pese un autre dossier que celui ou le trainer ecrit ses "
        "checkpoints : les tailles rapportees seraient toutes nulles."
    )
    assert given_records is records, (
        "la sonde ecrit dans une autre liste que celle que le rapport lit : "
        "le rapport dirait « AUCUNE sauvegarde » quoi qu'il arrive."
    )


def test_the_real_run_carries_no_rehearsal_instrument():
    """Hors repetition, la SONDE ne s'accroche pas : on ne met pas d'instrument
    neuf dans un chemin de 35 h pour le confort du log."""
    added, _records = _execute_probe_hook(rehearsal=False)
    assert [cb for cb in added if cb[0] == "sonde"] == []


def test_the_divergence_guard_is_hooked_in_the_REAL_run_too():
    """LA REGLE « rien de neuf dans le chemin paye » A UNE EXCEPTION, ET UNE
    SEULE, et elle s'est achetee a 66 $.

    Le garde de divergence n'est pas un instrument de confort : c'est lui qui
    coupe. Le run du 2026-09-04 a diverge au pas 230, rendait NaN au pas 320,
    et a continue jusqu'au pas 1207 -- 887 pas, ~25 h de L40S, sur des poids
    morts. Le decrocher hors repetition, c'est racheter ces 25 heures.

    Il est donc accroche dans les TROIS regimes -- fumee, repetition et run
    reel -- et ce test le verifie dans celui qui coute.
    """
    for rehearsal in (True, False):
        added, _records = _execute_probe_hook(rehearsal=rehearsal)
        assert ("garde-divergence",) in added, (
            "le garde de divergence n'est pas accroche au trainer "
            f"(REHEARSAL={rehearsal}) : plus rien n'arrete un run qui diverge."
        )
