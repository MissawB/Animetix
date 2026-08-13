"""Releve du cablage dependency_injector : services declares et sites d'injection."""

from __future__ import annotations

import ast
import re
from pathlib import Path

from .model import Consumer, Provider, WiringReport

CONTAINERS = "backend/api/animetix/containers"
SITES = "backend/api"
INJECTION = re.compile(r"Provide\[Container\.([a-z_][a-z_0-9]*)\.([a-z_][a-z_0-9]*)\]")
# providers.Container declare un sous-container, les trois autres sont des points
# d'extension : aucun n'est un service consommable.
NON_SERVICES = {"Container", "Dependency", "DependenciesContainer", "Configuration"}


def _nom_appel(appel: ast.Call) -> str:
    morceaux: list[str] = []
    noeud: ast.expr = appel.func
    while isinstance(noeud, ast.Attribute):
        morceaux.append(noeud.attr)
        noeud = noeud.value
    if isinstance(noeud, ast.Name):
        morceaux.append(noeud.id)
    return ".".join(reversed(morceaux))


def _affectations(corps: list[ast.stmt]):
    for noeud in corps:
        if (
            isinstance(noeud, ast.Assign)
            and len(noeud.targets) == 1
            and isinstance(noeud.targets[0], ast.Name)
            and isinstance(noeud.value, ast.Call)
        ):
            yield noeud.targets[0].id, noeud.value


def _sous_containers(chemin: Path) -> dict[str, str]:
    """Nom de classe du sous-container -> nom d'attribut dans Container."""
    arbre = ast.parse(chemin.read_text(encoding="utf-8", errors="replace"))
    resultat: dict[str, str] = {}
    for noeud in ast.walk(arbre):
        if not isinstance(noeud, ast.ClassDef):
            continue
        for attribut, appel in _affectations(noeud.body):
            if _nom_appel(appel) != "providers.Container":
                continue
            if appel.args and isinstance(appel.args[0], ast.Name):
                resultat[appel.args[0].id] = attribut
    return resultat


def _cible(appel: ast.Call) -> str:
    if not appel.args:
        return ""
    rendu = ast.unparse(appel.args[0])
    return rendu if len(rendu) <= 80 else rendu[:77] + "..."


def _providers(dossier: Path, sous_containers: dict[str, str]) -> list[Provider]:
    trouves: list[Provider] = []
    for chemin in sorted(dossier.glob("*.py")):
        arbre = ast.parse(chemin.read_text(encoding="utf-8", errors="replace"))
        for noeud in arbre.body:
            if not isinstance(noeud, ast.ClassDef):
                continue
            prefixe = sous_containers.get(noeud.name)
            if prefixe is None:
                continue
            for attribut, appel in _affectations(noeud.body):
                nom = _nom_appel(appel)
                if not nom.startswith("providers."):
                    continue
                type_provider = nom.split(".", 1)[1]
                if type_provider in NON_SERVICES:
                    continue
                trouves.append(
                    Provider(
                        chemin=f"{prefixe}.{attribut}",
                        nature=type_provider,
                        cible=_cible(appel),
                    )
                )
    return trouves


def _consumers(racine: Path) -> list[Consumer]:
    base = racine / SITES
    if not base.is_dir():
        return []
    trouves: set[Consumer] = set()
    for chemin in base.rglob("*.py"):
        if "__pycache__" in chemin.parts:
            continue
        texte = chemin.read_text(encoding="utf-8", errors="replace")
        for sous_container, service in INJECTION.findall(texte):
            trouves.add(
                Consumer(
                    fichier=chemin.relative_to(racine).as_posix(),
                    provider=f"{sous_container}.{service}",
                )
            )
    return sorted(trouves, key=lambda c: (c.fichier, c.provider))


def scanner_cablage(racine: Path) -> WiringReport:
    racine = racine.resolve()
    dossier = racine / CONTAINERS
    init = dossier / "__init__.py"
    if not init.is_file():
        return WiringReport(providers=[], consumers=_consumers(racine))
    sous_containers = _sous_containers(init)
    return WiringReport(
        providers=sorted(_providers(dossier, sous_containers), key=lambda p: p.chemin),
        consumers=_consumers(racine),
    )
