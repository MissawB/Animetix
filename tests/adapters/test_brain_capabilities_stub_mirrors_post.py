"""Le stub `TYPE_CHECKING` du mixin doit refléter la VRAIE signature de `_post`.

`BrainAPICapabilitiesMixin` n'hérite de rien qui définisse `_post` : mypy ne
voit, depuis ce fichier, que le stub déclaré sous `if TYPE_CHECKING`. Quand
`base_url` a été ajouté à `BrainAPIAdapter._post` sans être répercuté sur le
stub, le job `lint` est passé à 50 erreurs (`call-arg` + `attr-defined`) sur ce
seul module -- une dérive invisible pour pytest, et que seul un run mypy
complet (plusieurs minutes) révélait.

Ce test la mesure en millisecondes, par AST, sans invoquer mypy.
"""

import ast
import inspect
import pathlib

from adapters.inference.brain_api_adapter import BrainAPIAdapter

SOURCE = (
    pathlib.Path(__file__).resolve().parents[2]
    / "backend"
    / "adapters"
    / "inference"
    / "brain_api_capabilities.py"
).read_text(encoding="utf-8")


def _typechecking_stub(name: str) -> ast.FunctionDef:
    tree = ast.parse(SOURCE)
    for node in ast.walk(tree):
        if isinstance(node, ast.If) and ast.dump(node.test).find("TYPE_CHECKING") >= 0:
            for child in node.body:
                if isinstance(child, ast.FunctionDef) and child.name == name:
                    return child
    raise AssertionError(f"aucun stub TYPE_CHECKING pour {name!r} dans le mixin")


def test_post_stub_declares_every_real_parameter():
    stub = _typechecking_stub("_post")
    declared = {a.arg for a in stub.args.args} | {a.arg for a in stub.args.kwonlyargs}
    real = set(inspect.signature(BrainAPIAdapter._post).parameters)
    missing = real - declared
    assert not missing, (
        f"le stub de `_post` ne déclare pas {sorted(missing)} : chaque appel du "
        "mixin qui les passe devient une erreur mypy `call-arg`, et le job lint "
        "rougit sur du code parfaitement fonctionnel"
    )


def test_mixin_declares_the_attributes_it_reads_on_self():
    """`vision_api_url` est posé par `BrainAPIAdapter.__init__`, pas par le
    mixin : sans déclaration, chaque `self.vision_api_url` est un
    `attr-defined`."""
    tree = ast.parse(SOURCE)
    annotated = {
        node.target.id
        for node in ast.walk(tree)
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name)
    }
    read_on_self = {
        node.attr
        for node in ast.walk(tree)
        if isinstance(node, ast.Attribute)
        and isinstance(node.value, ast.Name)
        and node.value.id == "self"
        and node.attr.endswith(("_api_url", "_api_key"))
    }
    assert read_on_self, "le mixin est censé composer une URL de service"
    assert not (read_on_self - annotated), (
        f"{sorted(read_on_self - annotated)} sont lus sur `self` sans être "
        "déclarés dans le bloc TYPE_CHECKING du mixin"
    )
