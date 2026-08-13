"""Scan des imports relatifs du frontend : un PackageInfo par repertoire."""

from __future__ import annotations

import re
from pathlib import Path

from .model import FileEntry, PackageInfo

EXTENSIONS = (".ts", ".tsx")
REPERTOIRES_EXCLUS = {"node_modules", "__tests__", "dist", "coverage"}
SUFFIXES_EXCLUS = (".test.ts", ".test.tsx", ".stories.ts", ".stories.tsx", ".d.ts")
IMPORT_RELATIF = re.compile(r"""["'](\.\.?/[^"']+)["']""")


def _fichiers(racine: Path) -> list[Path]:
    base = racine / "frontend" / "src"
    if not base.is_dir():
        return []
    return sorted(
        chemin
        for chemin in base.rglob("*")
        if chemin.suffix in EXTENSIONS
        and chemin.is_file()
        and not REPERTOIRES_EXCLUS.intersection(chemin.parts)
        and not chemin.name.endswith(SUFFIXES_EXCLUS)
    )


def _resoudre(source: Path, cible: str) -> Path | None:
    brut = (source.parent / cible).resolve()
    # Le motif attrape toute chaine relative entre quotes, y compris './x.css'
    # ou './data.json'. N'accepter le chemin brut que s'il porte une extension
    # que l'on cartographie, sinon on cree des paquets sans note.
    candidats = [brut] if brut.suffix in EXTENSIONS and brut.is_file() else []
    candidats += [Path(str(brut) + extension) for extension in EXTENSIONS]
    candidats += [brut / f"index{extension}" for extension in EXTENSIONS]
    for candidat in candidats:
        if candidat.is_file():
            return candidat
    return None


def scanner_frontend(racine: Path) -> dict[str, PackageInfo]:
    racine = racine.resolve()
    paquets: dict[str, PackageInfo] = {}

    for fichier in _fichiers(racine):
        cle = fichier.parent.relative_to(racine).as_posix()
        paquet = paquets.setdefault(cle, PackageInfo(key=cle, kind="frontend"))
        texte = fichier.read_text(encoding="utf-8", errors="replace")
        paquet.files.append(
            FileEntry(
                path=fichier.relative_to(racine).as_posix(), loc=texte.count("\n") or 1
            )
        )
        for cible in IMPORT_RELATIF.findall(texte):
            resolu = _resoudre(fichier, cible)
            if resolu is None:
                continue
            destination = resolu.parent.relative_to(racine).as_posix()
            if destination != cle:
                paquet.imports_out.add(destination)

    # Meme garde que cote backend : une arete vers un repertoire sans note
    # produirait un wikilien mort dans la carte generee.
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
