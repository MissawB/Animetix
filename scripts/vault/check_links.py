"""Verifie que tout lien ecrit dans vault/ resout vers une note ou un fichier reel."""

from __future__ import annotations

import os
import re
from pathlib import Path

WIKILIEN = re.compile(r"\[\[([^\]\[]+)\]\]")
LIEN_MD = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")
REPERTOIRES_EXCLUS = {
    ".git",
    ".venv",
    ".venv-tools",
    ".claude",
    ".superpowers",
    "node_modules",
    "wandb",
    "checkpoints",
    "dist",
    "__pycache__",
}
# vault/ops/ est gitignore : ses notes existent en local, jamais dans un clone.
PREFIXES_TOLERES = ("ops/",)


def noms_de_notes(racine: Path) -> set[str]:
    """Tous les noms de notes du depot.

    Parcours par os.walk et non rglob : il faut elaguer frontend/node_modules,
    sinon le test met des dizaines de secondes a descendre dedans pour rien.
    """
    noms: set[str] = set()
    for dossier, sous_dossiers, fichiers in os.walk(racine):
        sous_dossiers[:] = [d for d in sous_dossiers if d not in REPERTOIRES_EXCLUS]
        for fichier in fichiers:
            if fichier.endswith(".md"):
                noms.add(fichier[: -len(".md")])
    return noms


def _cible_wikilien(brut: str) -> str:
    return brut.split("|", 1)[0].split("#", 1)[0].strip()


def verifier(racine: Path) -> list[str]:
    racine = racine.resolve()
    vault = racine / "vault"
    if not vault.is_dir():
        return []
    notes = noms_de_notes(racine)
    casses: list[str] = []

    for chemin in sorted(vault.rglob("*.md")):
        if "ops" in chemin.relative_to(vault).parts:
            continue
        origine = chemin.relative_to(racine).as_posix()
        texte = chemin.read_text(encoding="utf-8", errors="replace")

        for brut in WIKILIEN.findall(texte):
            cible = _cible_wikilien(brut)
            if not cible or cible.startswith(PREFIXES_TOLERES):
                continue
            if Path(cible).name not in notes:
                casses.append(f"{origine} : wikilien mort [[{cible}]]")

        for brut in LIEN_MD.findall(texte):
            if brut.startswith(("http://", "https://", "#", "mailto:")):
                continue
            relatif = brut.split("#", 1)[0]
            if not relatif:
                continue
            if not (chemin.parent / relatif).resolve().exists():
                casses.append(f"{origine} : lien relatif mort ({brut})")

    return casses
