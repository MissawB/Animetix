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


def _index_notes(racine: Path) -> dict[str, list[str]]:
    """Nom de note -> chemins relatifs qui le portent.

    Un meme nom peut exister a plusieurs endroits du depot (il y a cinq
    README.md). Un wikilien nu vers un nom ambigu est un defaut : le lecteur
    ne peut pas savoir ou il mene, et aucune suppression ne le cassera.

    Parcours par os.walk et non rglob : il faut elaguer frontend/node_modules,
    sinon le test met des dizaines de secondes a descendre dedans pour rien.
    """
    index: dict[str, list[str]] = {}
    for dossier, sous_dossiers, fichiers in os.walk(racine):
        sous_dossiers[:] = [d for d in sous_dossiers if d not in REPERTOIRES_EXCLUS]
        for fichier in fichiers:
            if fichier.endswith(".md"):
                stem = fichier[: -len(".md")]
                chemin_rel = (
                    Path(dossier).relative_to(racine).joinpath(fichier).as_posix()
                )
                if stem not in index:
                    index[stem] = []
                index[stem].append(chemin_rel)
    return index


def noms_de_notes(racine: Path) -> set[str]:
    """Tous les noms de notes du depot.

    Voir _index_notes pour les details du parcours.
    """
    return set(_index_notes(racine).keys())


def _cible_wikilien(brut: str) -> str:
    return brut.split("|", 1)[0].split("#", 1)[0].strip()


def verifier(racine: Path) -> list[str]:
    racine = racine.resolve()
    vault = racine / "vault"
    if not vault.is_dir():
        return []
    index = _index_notes(racine)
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
            # Pour un cible sans /, verifier l'unicite du nom.
            if "/" not in cible:
                chemins = index.get(cible, [])
                if not chemins:
                    casses.append(f"{origine} : wikilien mort [[{cible}]]")
                elif len(chemins) > 1:
                    affichage = ", ".join(sorted(chemins)[:3])
                    if len(chemins) > 3:
                        affichage += f"... (+{len(chemins) - 3})"
                    casses.append(
                        f"{origine} : wikilien ambigu [[{cible}]] — {len(chemins)} fichiers portent ce nom : {affichage}"
                    )
            else:
                # Une cible avec / est un chemin relatif : utiliser la validation existante.
                if Path(cible).name not in index:
                    casses.append(f"{origine} : wikilien mort [[{cible}]]")

        # Limitations connues : un lien vers un repertoire compte comme resolu,
        # et les liens dans les blocs de code are-bruts sont verifies comme s'ils etaient vivants.
        for brut in LIEN_MD.findall(texte):
            if brut.startswith(("http://", "https://", "#", "mailto:")):
                continue
            relatif = brut.split("#", 1)[0]
            if not relatif:
                continue
            if not (chemin.parent / relatif).resolve().exists():
                casses.append(f"{origine} : lien relatif mort ({brut})")

    return casses
