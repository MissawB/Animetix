"""Garde : un service DI ne doit pas être branché sur une classe qui n'a pas
les méthodes qu'il appelle.

Ce défaut a produit cinq occurrences dans ce dépôt, toutes avec une suite verte
de bout en bout : les tests remplaçaient le service ENTIER par un `MagicMock`,
qui répond à n'importe quel nom de méthode. Un test qui mocke ce qu'il devrait
vérifier ne peut rien prouver du câblage.

Le contrôle est **entièrement statique** : on lit le source des classes, on ne
les importe jamais. Une première version les importait via `LazyClass` — elle
tirait toute la pile ML et ajoutait ~4 min à `tests/api`, en plus de risquer la
purge `torch`/`tokenizers` du conftest. Ici, rien n'est chargé.

  1. pour chaque provider, situer la classe cible (`LazyClass` → fichier.py) ;
  2. dans son `__init__`, relever les passe-plats `self.<attr> = <param>` ;
  3. relever les `self.<attr>.<méthode>()` APPELÉES dans le corps de la classe ;
  4. situer le provider passé pour `<param>` et vérifier que sa classe déclare
     ces méthodes.

Volontairement conservateur — le silence vaut mieux qu'un faux positif :
  * on n'impute une méthode à un provider que sur un passe-plat DIRECT
    (`self.x = param`, ou `self.x = a or b`) ; `self.x = param.attr` ou
    `self.x = Klass(param)` sont ignorés ;
  * une classe dont une classe de base est hors d'atteinte, ou qui définit
    `__getattr__`, est réputée tout déclarer.
"""

import ast
import os
from typing import Optional, Set, Tuple

from animetix.containers import Container
from dependency_injector import providers

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
# `pytest.ini` déclare ces racines dans `pythonpath` ; on résout les modules à
# la main pour n'importer aucun service.
SOURCE_ROOTS = (
    REPO_ROOT,
    os.path.join(REPO_ROOT, "backend"),
    os.path.join(REPO_ROOT, "backend", "api"),
)

# Câblages cassés déjà connus, chacun suivi dans TODO.md. La liste doit
# RÉTRÉCIR : y ajouter une entrée demande de justifier pourquoi un service
# appelle une méthode que son collaborateur n'a pas.
KNOWN_BROKEN = {
    # `heal_node` appelle `self.repository.get_media_by_id(media_id)`, qui
    # n'existe sur AUCUNE classe du dépôt. Le port n'expose que
    # `get_media_item(media_type, external_id)` : il faut un type de média, que
    # `heal_node` n'a pas. Ce n'est donc pas un renommage mais une décision de
    # port. Atteignable par POST {"action": "heal"} sur `GraphDebuggerView`.
    ("graph_healer_service", "repository", "get_media_by_id"),
}

_MODULE_CACHE: dict = {}


def _module_tree(module_name: str) -> Optional[ast.Module]:
    """AST d'un module, sans jamais l'importer."""
    if module_name in _MODULE_CACHE:
        return _MODULE_CACHE[module_name]
    relative = module_name.replace(".", os.sep) + ".py"
    tree = None
    for root in SOURCE_ROOTS:
        path = os.path.join(root, relative)
        if os.path.isfile(path):
            try:
                with open(path, encoding="utf-8") as handle:
                    tree = ast.parse(handle.read())
            except (OSError, SyntaxError):
                tree = None
            break
    _MODULE_CACHE[module_name] = tree
    return tree


def _class_node(module_name: str, class_name: str) -> Optional[ast.ClassDef]:
    tree = _module_tree(module_name)
    if tree is None:
        return None
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.name == class_name:
            return node
    return None


def _target(provider) -> Optional[Tuple[str, str]]:
    """(module, classe) fournis par un provider, ou None."""
    provides = getattr(provider, "provides", None)
    if provides is None:
        return None
    if provides.__class__.__name__ == "LazyClass":
        return provides.module_name, provides.class_name
    return None


def _passthrough_attrs(node: ast.ClassDef) -> dict:
    """`self.X = param` → {X: {noms de paramètres}}."""
    out: dict = {}
    for func in ast.walk(node):
        if not (isinstance(func, ast.FunctionDef) and func.name == "__init__"):
            continue
        for stmt in ast.walk(func):
            if not isinstance(stmt, ast.Assign):
                continue
            value = stmt.value
            if isinstance(value, ast.Name):
                names = {value.id}
            elif isinstance(value, ast.BoolOp) and all(
                isinstance(v, ast.Name) for v in value.values
            ):
                names = {v.id for v in value.values}
            else:
                continue
            for target in stmt.targets:
                if (
                    isinstance(target, ast.Attribute)
                    and isinstance(target.value, ast.Name)
                    and target.value.id == "self"
                ):
                    out.setdefault(target.attr, set()).update(names)
    return out


def _called_methods(node: ast.ClassDef) -> dict:
    """`self.X.method(...)` appelée → {X: {méthodes}}."""
    out: dict = {}
    for sub in ast.walk(node):
        if not isinstance(sub, ast.Call):
            continue
        func = sub.func
        if (
            isinstance(func, ast.Attribute)
            and isinstance(func.value, ast.Attribute)
            and isinstance(func.value.value, ast.Name)
            and func.value.value.id == "self"
        ):
            out.setdefault(func.value.attr, set()).add(func.attr)
    return out


def _import_map(module_name: str) -> dict:
    """{nom local: module d'origine} pour résoudre les classes de base."""
    tree = _module_tree(module_name)
    if tree is None:
        return {}
    parts = module_name.split(".")
    out = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            if node.level:
                # Import relatif : `level` remonte depuis le package courant.
                package = parts[: max(0, len(parts) - node.level)]
                origin = ".".join(package + ([node.module] if node.module else []))
            else:
                origin = node.module or ""
            for alias in node.names:
                out[alias.asname or alias.name] = (origin, alias.name)
    return out


def _declared_names(
    module_name: str, node: ast.ClassDef, _seen=None
) -> Optional[Set[str]]:
    """Tout ce que la classe expose, bases comprises. None si on ne peut pas
    conclure (base hors d'atteinte, ou `__getattr__` qui sert n'importe quoi)."""
    _seen = _seen or set()
    key = (module_name, node.name)
    if key in _seen:
        return set()
    _seen.add(key)

    names: Set[str] = set()
    for item in node.body:
        if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if item.name == "__getattr__":
                return None
            names.add(item.name)
        elif isinstance(item, ast.Assign):
            for target in item.targets:
                if isinstance(target, ast.Name):
                    names.add(target.id)
    for sub in ast.walk(node):
        if (
            isinstance(sub, ast.Attribute)
            and isinstance(sub.value, ast.Name)
            and sub.value.id == "self"
            and isinstance(sub.ctx, ast.Store)
        ):
            names.add(sub.attr)

    imports = _import_map(module_name)
    for base in node.bases:
        if isinstance(base, ast.Name):
            base_name = base.id
        elif isinstance(base, ast.Attribute):
            base_name = base.attr
        else:
            return None
        if base_name in ("object", "ABC", "Protocol"):
            continue
        # Base définie dans le même module ?
        base_node = _class_node(module_name, base_name)
        base_module = module_name
        if base_node is None:
            origin = imports.get(base_name)
            if origin is None:
                return None
            base_module, original = origin
            base_node = _class_node(base_module, original)
        if base_node is None:
            return None
        inherited = _declared_names(base_module, base_node, _seen)
        if inherited is None:
            return None
        names |= inherited
    return names


def _find_broken_wirings() -> Set[Tuple[str, str, str]]:
    findings: Set[Tuple[str, str, str]] = set()
    for sub_name in ("core", "agentic", "persistence", "inference", "infrastructure"):
        sub_container = getattr(Container, sub_name, None)
        if sub_container is None:
            continue
        for provider_name, provider in dict(sub_container.providers).items():
            target = _target(provider)
            if target is None:
                continue
            node = _class_node(*target)
            if node is None:
                continue
            sources = _passthrough_attrs(node)
            kwargs = dict(getattr(provider, "kwargs", {}) or {})
            for attr, methods in _called_methods(node).items():
                for param in sources.get(attr, ()):
                    dependency = kwargs.get(param)
                    if not isinstance(dependency, providers.Provider):
                        continue
                    dep_target = _target(dependency)
                    if dep_target is None:
                        continue
                    dep_node = _class_node(*dep_target)
                    if dep_node is None:
                        continue
                    declared = _declared_names(dep_target[0], dep_node)
                    if declared is None:
                        continue
                    for method in methods:
                        if method not in declared:
                            findings.add((provider_name, param, method))
    return findings


def test_no_service_is_wired_to_a_class_missing_the_methods_it_calls():
    regressions = _find_broken_wirings() - KNOWN_BROKEN

    assert not regressions, (
        "Câblage DI cassé (le service appelle une méthode que son "
        "collaborateur n'a pas) :\n"
        + "\n".join(
            f"  container.{provider}: self.{param}.{method}() n'existe pas"
            for provider, param, method in sorted(regressions)
        )
    )


def test_the_known_broken_list_does_not_rot():
    """Une entrée de `KNOWN_BROKEN` réparée doit sortir de la liste, sinon la
    garde s'affaiblit en silence au fil des corrections."""
    fixed = KNOWN_BROKEN - _find_broken_wirings()

    assert (
        not fixed
    ), "Ces câblages sont réparés : les retirer de KNOWN_BROKEN :\n" + "\n".join(
        f"  {entry}" for entry in sorted(fixed)
    )


def test_the_guard_actually_inspects_the_container():
    """Sans ça, la garde peut « passer » en n'inspectant rien du tout — c'est
    exactement ce qui est arrivé à la première version de ce contrôle, dont le
    `getattr(provider, "provides", None)` avalait une `AttributeError` et
    rendait zéro provider.
    """
    resolved = 0
    for sub_name in ("core", "agentic", "persistence", "inference", "infrastructure"):
        sub_container = getattr(Container, sub_name, None)
        if sub_container is None:
            continue
        for provider in dict(sub_container.providers).values():
            target = _target(provider)
            if target and _class_node(*target) is not None:
                resolved += 1

    assert resolved > 80, f"Seules {resolved} classes de providers résolues"
