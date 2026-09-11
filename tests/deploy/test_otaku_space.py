"""Gardes du Space Gradio qui sert l'adaptateur otaku.

Le Space vit sur huggingface.co et personne n'execute son `app.py` ici : ces
tests lisent donc la SOURCE VERSIONNEE, qui est ce qui y est televerse. Ils
existent parce que ce Space a trois facons de mentir en silence -- servir la
base en annoncant le fine-tune, interroger le modele sous une invite systeme
qu'il n'a jamais vue, ou reinstaller un torch sans les noyaux de la carte.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SPACE = ROOT / "scripts" / "deploy" / "huggingface" / "space"
APP = SPACE / "app.py"
TRAINING = ROOT / "scripts" / "training" / "train_otaku_qwen38.py"


def _literals(source: Path, names: set[str]) -> dict[str, str]:
    """Les affectations de constantes de haut niveau, sans importer le module.

    Importer `app.py` chargerait 22 Go de poids ; importer le script
    d'entrainement lancerait un entrainement.
    """
    tree = ast.parse(source.read_text(encoding="utf-8"))
    found: dict[str, str] = {}
    for node in tree.body:
        if not isinstance(node, ast.Assign):
            continue
        for target in node.targets:
            if isinstance(target, ast.Name) and target.id in names:
                try:
                    found[target.id] = ast.literal_eval(node.value)
                except ValueError:
                    pass
    return found


@pytest.mark.parametrize("name", ["SYSTEM_FR", "SYSTEM_EN"])
def test_the_space_asks_under_the_prompt_the_adapter_was_trained_on(name):
    """Une invite systeme qui derive mesure un regime jamais entraine.

    La barriere a interroge chaque question retenue avec SON invite ; c'est ce
    qui a fait passer le rappel IDF de 0,331 a 0,431. Reformuler ici, meme
    joliment, invaliderait silencieusement ce que le Space annonce.
    """
    space = _literals(APP, {name})
    training = _literals(TRAINING, {name})
    assert name in space, f"{name} absent de {APP}"
    assert name in training, f"{name} absent de {TRAINING}"
    assert space[name] == training[name]


def _peft_call() -> ast.Call:
    tree = ast.parse(APP.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "from_pretrained"
            and isinstance(node.func.value, ast.Name)
            and node.func.value.id == "PeftModel"
        ):
            return node
    raise AssertionError("aucun appel PeftModel.from_pretrained dans app.py")


def test_the_adapter_is_read_into_ram_and_not_onto_cuda():
    """Sans `torch_device="cpu"`, le Space ne demarre pas du tout.

    peft appelle `infer_device()`, qui repond "cuda" parce que `spaces` a
    patche `torch.cuda.is_available()`, puis passe ce "cuda" a safetensors, qui
    alloue directement sur le peripherique -- hors de portee du patch. Mesure
    sur ce Space le 2026-09-09 : `RuntimeError: No CUDA GPUs are available`.
    """
    keywords = {kw.arg: kw.value for kw in _peft_call().keywords}
    assert "torch_device" in keywords, (
        "PeftModel.from_pretrained sans torch_device : peft deduira 'cuda' du "
        "torch.cuda.is_available() monkey-patche par spaces"
    )
    assert ast.literal_eval(keywords["torch_device"]) == "cpu"


def _extract_function(name: str):
    """Compile UNE fonction de app.py, sans executer le reste du module."""
    tree = ast.parse(APP.read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == name:
            module = ast.Module(body=[node], type_ignores=[])
            namespace: dict = {}
            exec(compile(module, str(APP), "exec"), namespace)  # noqa: S102
            return namespace[name]
    raise AssertionError(f"{name} introuvable dans {APP}")


class _Parameter:
    """Le strict minimum de l'interface torch que la garde utilise."""

    def __init__(self, value: float) -> None:
        self._value = value

    def detach(self):
        return self

    def abs(self):
        return self

    def max(self):
        return self._value

    def __float__(self) -> float:
        return float(self._value)


class _Model:
    def __init__(self, parameters) -> None:
        self._parameters = parameters

    def named_parameters(self):
        return iter(self._parameters)


def test_the_startup_guard_rejects_an_adapter_that_never_loaded():
    """Tous les `lora_B` a zero : les couches LoRA valent l'identite.

    C'est exactement l'etat d'un adaptateur injecte mais jamais charge, et il
    est indiscernable du fine-tune depuis l'interface.
    """
    guard = _extract_function("_adapter_is_live")
    dead = _Model(
        [
            (
                "base_model.model.layers.0.self_attn.q_proj.lora_A.default.weight",
                _Parameter(0.31),
            ),
            (
                "base_model.model.layers.0.self_attn.q_proj.lora_B.default.weight",
                _Parameter(0.0),
            ),
            (
                "base_model.model.layers.1.mlp.down_proj.lora_B.default.weight",
                _Parameter(0.0),
            ),
        ]
    )
    assert guard(dead) is None


def test_the_startup_guard_accepts_a_loaded_adapter():
    """L'autre direction : une garde qui refuse tout ne garde rien.

    `lora_A` non nul ne suffit pas -- il est tire au hasard a l'injection, donc
    une garde qui le regarderait passerait sur un adaptateur vide.
    """
    guard = _extract_function("_adapter_is_live")
    live = _Model(
        [
            (
                "base_model.model.layers.0.self_attn.q_proj.lora_A.default.weight",
                _Parameter(0.31),
            ),
            (
                "base_model.model.layers.0.self_attn.q_proj.lora_B.default.weight",
                _Parameter(0.0),
            ),
            (
                "base_model.model.layers.1.mlp.down_proj.lora_B.default.weight",
                _Parameter(0.004),
            ),
        ]
    )
    assert guard(live) == (
        "base_model.model.layers.1.mlp.down_proj.lora_B.default.weight"
    )


def test_the_startup_refuses_instead_of_warning():
    """Un avertissement dans les journaux d'un Space n'est lu par personne."""
    source = APP.read_text(encoding="utf-8")
    assert (
        "raise SystemExit(" in source
    ), "la garde doit empecher le demarrage, pas seulement se plaindre"


@pytest.mark.parametrize("forbidden", ["torch", "torchvision", "spaces"])
def test_requirements_leave_the_platform_stack_alone(forbidden):
    """Epingler torch le fait reinstaller sans les noyaux sm_120 du backend ;
    epingler `spaces` fait echouer la resolution pip, la plateforme ayant deja
    sa propre version."""
    declared = {
        re.split(r"[=<>!~ ]", line.strip(), maxsplit=1)[0]
        for line in (SPACE / "requirements.txt")
        .read_text(encoding="utf-8")
        .splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    }
    assert forbidden not in declared


def test_requirements_pin_the_stack_that_wrote_the_adapter():
    """peft lit un adaptateur ecrit par une autre version en ignorant des cles
    en silence : les couches manquantes valent alors l'identite."""
    text = (SPACE / "requirements.txt").read_text(encoding="utf-8")
    entrypoint = (
        ROOT / "scripts" / "deploy" / "huggingface" / "hf_job_entrypoint.py"
    ).read_text(encoding="utf-8")
    for package in ("peft", "transformers", "accelerate", "bitsandbytes"):
        pin = re.search(rf'"({re.escape(package)}==[^"]+)"', entrypoint)
        assert pin, f"{package} n'est pas epingle dans hf_job_entrypoint.py"
        assert pin.group(1) in text, (
            f"le Space doit servir avec {pin.group(1)}, la version qui a produit "
            "l'adaptateur"
        )


def test_the_readme_declares_a_gradio_space_with_a_pinned_python():
    """Docker et Static ne peuvent pas etre ordonnances sur ZeroGPU, et sans
    `python_version` le Space retombe sur le Python par defaut du runtime."""
    header = (SPACE / "README.md").read_text(encoding="utf-8")
    assert header.startswith("---"), "frontmatter absent"
    front = header.split("---", 2)[1]
    assert re.search(r"^sdk:\s*gradio\s*$", front, re.M)
    assert re.search(r"^python_version:\s*\"3\.\d+", front, re.M)


def _call(func_name: str, attr_of: str | None = None) -> ast.Call:
    tree = ast.parse(APP.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
            continue
        if node.func.attr != func_name:
            continue
        if attr_of is None or (
            isinstance(node.func.value, ast.Name) and node.func.value.id == attr_of
        ):
            return node
    raise AssertionError(f"aucun appel {attr_of or ''}.{func_name} dans app.py")


def test_the_theme_and_css_are_passed_to_launch_not_to_blocks():
    """Sur Blocks(), gradio 6 les ignore en ne levant qu'un UserWarning.

    Le Space serait alors servi sans thema ni feuille de style, sans la moindre
    erreur dans les journaux. Mesure sur gradio 6.11 : `theme_hash` est absent
    de la configuration tant que les deux ne sont pas sur launch().
    """
    blocks = {kw.arg for kw in _call("Blocks", attr_of="gr").keywords}
    assert not blocks & {
        "theme",
        "css",
    }, "theme/css sur Blocks() sont ignores depuis gradio 6.0"
    launched = {kw.arg for kw in _call("launch", attr_of="demo").keywords}
    assert {
        "theme",
        "css",
    } <= launched, (
        "sans theme ni css sur launch(), le Space est servi sans mise en forme"
    )


# ---------------------------------------------------------------------------
# La bulle qui montre le prompt
# ---------------------------------------------------------------------------


def _function(name: str) -> ast.FunctionDef:
    """Le noeud d'UNE fonction de haut niveau de app.py."""
    tree = ast.parse(APP.read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == name:
            return node
    raise AssertionError(f"fonction {name} absente de {APP}")


def _called_names(node: ast.AST) -> set[str]:
    """Noms des fonctions appelees dans `node`, attributs compris."""
    names = set()
    for child in ast.walk(node):
        if not isinstance(child, ast.Call):
            continue
        if isinstance(child.func, ast.Name):
            names.add(child.func.id)
        elif isinstance(child.func, ast.Attribute):
            names.add(child.func.attr)
    return names


@pytest.mark.parametrize("caller", ["_stream", "prompt_preview"])
def test_the_bubble_and_the_generation_share_one_prompt_builder(caller):
    """La bulle doit montrer ce qui PART, pas une reconstitution plausible.

    Tout l'interet d'afficher le prompt est qu'on puisse le croire. Deux appels
    separes a `apply_chat_template` deriveraient au premier changement
    d'option -- et une bulle qui affiche un prompt que personne n'envoie est
    pire que pas de bulle du tout : elle donne une fausse assurance.
    """
    assert "build_prompt" in _called_names(_function(caller))


def test_the_chat_template_is_applied_in_exactly_one_place():
    """L'autre moitie du garde ci-dessus : `build_prompt` doit rester le SEUL
    endroit qui applique le gabarit, sinon un troisieme appelant peut naitre
    sans que le test parametre ne le voie."""
    tree = ast.parse(APP.read_text(encoding="utf-8"))
    applications = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "apply_chat_template"
    ]
    assert len(applications) == 1, (
        f"{len(applications)} appels a apply_chat_template : la bulle et la "
        "generation peuvent diverger"
    )


def test_the_prompt_bubble_does_not_reserve_a_gpu_slot():
    """Composer une chaine de caracteres ne doit pas couter du quota ZeroGPU.

    Un `@spaces.GPU` ici rendrait la bulle indisponible exactement quand le
    quota est epuise -- c'est-a-dire au moment ou l'on veut verifier ce qu'on
    envoie.
    """
    decorators = _called_names(
        ast.Module(body=_function("prompt_preview").decorator_list, type_ignores=[])
    )
    assert "GPU" not in decorators


def test_the_answer_endpoint_keeps_its_two_outputs():
    """`scripts/training/run_gold_set_comparison.py` appelle /answer et
    depaquete DEUX valeurs. Ajouter une sortie a `answer` pour alimenter la
    bulle casserait le harnais de mesure sans qu'aucun test du Space ne bouge.
    """
    tree = ast.parse(APP.read_text(encoding="utf-8"))
    named = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and any(
            kw.arg == "api_name"
            and isinstance(kw.value, ast.Constant)
            and kw.value.value == "answer"
            for kw in node.keywords
        )
    ]
    assert len(named) == 1, "un seul declencheur doit porter api_name='answer'"
    outputs = next(kw.value for kw in named[0].keywords if kw.arg == "outputs")
    assert isinstance(outputs, ast.List) and len(outputs.elts) == 2


def _published_text_outside_the_training_prompt() -> dict[str, str]:
    """Les trois fichiers que le Space publie, l'invite systeme retiree.

    `SYSTEM_FR` / `SYSTEM_EN` portent le nom du persona d'entrainement et
    DOIVENT le garder (voir le test de verbatim plus haut) : leurs lignes sont
    le seul endroit ou ce nom a le droit d'apparaitre.
    """
    lines = APP.read_text(encoding="utf-8").splitlines(keepends=True)
    tree = ast.parse("".join(lines))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id in {"SYSTEM_FR", "SYSTEM_EN"}
            for t in node.targets
        ):
            for i in range(node.lineno - 1, node.end_lineno):
                lines[i] = ""
    return {
        "app.py": "".join(lines),
        "README.md": (SPACE / "README.md").read_text(encoding="utf-8"),
        "requirements.txt": (SPACE / "requirements.txt").read_text(encoding="utf-8"),
    }


@pytest.mark.parametrize("published", ["app.py", "README.md", "requirements.txt"])
def test_the_space_presents_itself_as_a_standalone_entity(published):
    """Le Space est une entite a part, pas une vitrine du projet.

    Deux fuites, toutes deux visibles depuis l'onglet Files d'un Space public :
    le nom du projet dans le texte affiche, et les chemins `scripts/...` du
    depot dans les commentaires -- un lecteur les suit et retombe sur le
    projet entier.
    """
    text = _published_text_outside_the_training_prompt()[published]
    assert not re.search(
        r"animetix", text, re.I
    ), f"{published} nomme le projet en dehors de l'invite d'entrainement"
    assert not re.search(r"\bscripts/", text), f"{published} cite un chemin du depot"
