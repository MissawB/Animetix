"""Regenere vault/carte/ : une note par repertoire de code, plus l'index et le cablage.

Usage : python -m scripts.vault.generate_map [--racine .] [--sortie vault/carte]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .render import render_index, render_package, render_wiring, slug
from .scan_backend import scanner_backend
from .scan_frontend import scanner_frontend
from .scan_wiring import scanner_cablage


def _ecrire(chemin: Path, contenu: str) -> None:
    chemin.write_text(contenu, encoding="utf-8", newline="\n")


def generer(racine: Path, sortie: Path) -> int:
    racine = racine.resolve()
    paquets = {**scanner_backend(racine), **scanner_frontend(racine)}
    cablage = scanner_cablage(racine)

    sortie.mkdir(parents=True, exist_ok=True)
    for ancienne in sortie.glob("*.md"):
        ancienne.unlink()

    for paquet in paquets.values():
        _ecrire(sortie / f"{slug(paquet.key)}.md", render_package(paquet))
    _ecrire(sortie / "cablage-di.md", render_wiring(cablage))
    _ecrire(sortie / "index.md", render_index(list(paquets.values())))
    return len(paquets) + 2


def main(argv: list[str] | None = None) -> int:
    analyseur = argparse.ArgumentParser(
        description="Regenere la carte du code du vault Obsidian."
    )
    analyseur.add_argument("--racine", default=".", help="racine du depot")
    analyseur.add_argument(
        "--sortie", default="vault/carte", help="dossier de sortie, relatif a la racine"
    )
    arguments = analyseur.parse_args(argv)
    racine = Path(arguments.racine).resolve()
    ecrits = generer(racine, racine / arguments.sortie)
    print(f"{ecrits} notes ecrites dans {arguments.sortie}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
