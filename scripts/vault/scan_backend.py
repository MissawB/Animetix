"""Scan AST du backend : un PackageInfo par repertoire Python."""

from __future__ import annotations

import ast
from pathlib import Path

from .model import FileEntry, PackageInfo

# Ordre significatif : backend/api doit gagner pour les fichiers qui en dependent,
# sinon les imports relatifs remontants se resolvent sur le mauvais paquet.
RACINES_PYTHONPATH = ("backend/api", "backend")
REPERTOIRES_EXCLUS = {"__pycache__", "migrations", "node_modules", ".venv"}


def _fichiers_python(racine: Path) -> list[Path]:
    dossier = racine / "backend"
    if not dossier.is_dir():
        return []
    return sorted(
        chemin
        for chemin in dossier.rglob("*.py")
        if not REPERTOIRES_EXCLUS.intersection(chemin.parts)
    )


def _cle(racine: Path, fichier: Path) -> str:
    return fichier.parent.relative_to(racine).as_posix()


def _index_modules(racine: Path, fichiers: list[Path]) -> dict[str, str]:
    """Nom de module pointe -> cle du paquet qui le contient."""
    index: dict[str, str] = {}
    for fichier in fichiers:
        relatif = fichier.relative_to(racine).as_posix()
        for prefixe in RACINES_PYTHONPATH:
            if not relatif.startswith(prefixe + "/"):
                continue
            interne = relatif[len(prefixe) + 1 : -len(".py")]
            segments = interne.split("/")
            index[".".join(segments)] = _cle(racine, fichier)
            for taille in range(1, len(segments)):
                dossier = racine.joinpath(prefixe, *segments[:taille])
                index.setdefault(
                    ".".join(segments[:taille]), dossier.relative_to(racine).as_posix()
                )
    return index


def _paquet_dotte(racine: Path, fichier: Path) -> str:
    relatif = fichier.relative_to(racine).as_posix()
    for prefixe in RACINES_PYTHONPATH:
        if relatif.startswith(prefixe + "/"):
            interne = relatif[len(prefixe) + 1 : -len(".py")]
            return ".".join(interne.split("/")[:-1])
    return ""


def _cibles(arbre: ast.AST, paquet_courant: str) -> set[str]:
    cibles: set[str] = set()
    for noeud in ast.walk(arbre):
        if isinstance(noeud, ast.Import):
            for alias in noeud.names:
                cibles.add(alias.name)
        elif isinstance(noeud, ast.ImportFrom):
            if not noeud.level:
                if noeud.module:
                    cibles.add(noeud.module)
                continue
            base = paquet_courant.split(".") if paquet_courant else []
            garde = len(base) - (noeud.level - 1)
            if garde < 0:
                continue
            morceaux = base[:garde] + ([noeud.module] if noeud.module else [])
            if morceaux:
                cibles.add(".".join(morceaux))
    return cibles


def _resoudre(cible: str, index: dict[str, str]) -> str | None:
    segments = cible.split(".")
    for taille in range(len(segments), 0, -1):
        candidat = ".".join(segments[:taille])
        if candidat in index:
            return index[candidat]
    return None


def scanner_backend(racine: Path) -> dict[str, PackageInfo]:
    racine = racine.resolve()
    fichiers = _fichiers_python(racine)
    index = _index_modules(racine, fichiers)
    paquets: dict[str, PackageInfo] = {}

    for fichier in fichiers:
        cle = _cle(racine, fichier)
        paquet = paquets.setdefault(cle, PackageInfo(key=cle, kind="backend"))
        texte = fichier.read_text(encoding="utf-8", errors="replace")
        paquet.files.append(
            FileEntry(
                path=fichier.relative_to(racine).as_posix(), loc=texte.count("\n") or 1
            )
        )
        try:
            arbre = ast.parse(texte)
        except SyntaxError:
            continue
        for cible in _cibles(arbre, _paquet_dotte(racine, fichier)):
            destination = _resoudre(cible, index)
            if destination and destination != cle:
                paquet.imports_out.add(destination)

    # L'index enregistre aussi les prefixes de paquet, y compris des repertoires
    # qui ne contiennent aucun .py directement (uniquement des sous-paquets).
    # Ces cles n'ont pas de note : sans cet elagage, la carte generee contient
    # des wikiliens morts et le verificateur de liens echoue.
    for paquet in paquets.values():
        paquet.imports_out &= paquets.keys()

    for paquet in paquets.values():
        for destination in paquet.imports_out:
            # L'elagage ci-dessus rend ce test inutile en pratique, mais la garde-fou
            # l'exige pour garantir que seule l'assertion (pas un KeyError) reveile
            # les aretes mortes si l'elagage est oublie.
            if destination in paquets:
                paquets[destination].imports_in.add(paquet.key)
    return paquets
