"""Reecrit un dump `gcloud sql export sql` pour qu'il se rejoue sur Neon.

Cloud SQL emet des `OWNER TO postgres` et des droits sur les roles
`cloudsqlsuperuser` / `cloudsqladmin`, qui n'existent pas chez Neon. On les
retire plutot que de les traduire : la restauration se fait sous
`neondb_owner`, qui possede donc tout ce qu'il cree.

DANGER, et c'est la raison d'etre de la machine a etats ci-dessous : un dump
Postgres transporte ses donnees en clair dans des blocs ``COPY ... FROM
stdin`` termines par un ``\\.`` seul sur sa ligne. Un synopsis d'anime peut
litteralement commencer par ``GRANT ALL ON ...``. Un filtre ligne a ligne
naif supprimerait cette ligne de donnees et produirait sur Neon une table
silencieusement incomplete -- qui passe le controle de parite si l'on ne
compte que les tables, et pas les lignes.

Usage :
    python scripts/deploy/gcp/neon_dump_rewrite.py < dump.sql > dump.neon.sql
"""

from __future__ import annotations

import io
import re
import sys
from typing import Iterable, Iterator, Optional

_DROP = re.compile(
    r"^\s*(?:"
    r"ALTER\s+\w+\s+.*\s+OWNER\s+TO\s+"
    r"|(?:GRANT|REVOKE)\b.*\b(?:cloudsqlsuperuser|cloudsqladmin|postgres)\b"
    r"|CREATE\s+EXTENSION\b"
    r"|COMMENT\s+ON\s+EXTENSION\b"
    r"|(?:CREATE|ALTER|DROP)\s+ROLE\b"
    r")",
    re.IGNORECASE,
)

_COPY_START = re.compile(
    r"^\s*COPY\s+(?P<target>[\w.\"]+)\s*\(.*\bFROM\s+stdin\s*;", re.IGNORECASE
)

# Schemas qui n'existent que sur Cloud SQL. `google_ml` est cree par
# l'extension `google_ml_integration`, qui n'existe pas chez Neon : puisque
# le CREATE EXTENSION est filtre, le schema sera absent et ses blocs COPY
# feraient tomber toute la restauration sous ON_ERROR_STOP.
# Releve sur le dump reel du 2026-09-10 : `auth_info`, `model_family_info` et
# `models`, les trois vides.
_DROP_SCHEMAS = frozenset({"google_ml"})


def rewrite_line(line: str) -> Optional[str]:
    """Filtre une ligne de DDL. ``None`` = a retirer.

    Ne connait rien aux blocs ``COPY`` : ne l'appeler que sur du DDL, ou
    passer par :func:`rewrite_dump` qui, lui, tient l'etat.
    """
    return None if _DROP.match(line) else line


def iter_rewrite(lines: Iterable[str], stats: Optional[dict] = None) -> Iterator[str]:
    """Filtre un dump **en flux**, en respectant les blocs de donnees.

    Rend les lignes conservees une par une et renseigne ``stats['dropped']``
    au fur et a mesure. Le job Cloud Run enchaine telechargement, filtre et
    ``psql`` dans un seul tube : sans generateur, il faudrait dimensionner sa
    memoire sur la taille du dump (236 Mio, et ca ne fera que croitre).
    """
    dropped = 0
    in_copy = False
    skipping_copy: Optional[str] = None  # nom du bloc COPY en cours de rejet

    if stats is None:
        stats = {}
    stats["dropped"] = 0

    for line in lines:
        if skipping_copy is not None:
            dropped += 1
            stats["dropped"] = dropped
            if line.rstrip("\r\n") == "\\.":
                skipping_copy = None
            elif line.strip():
                raise ValueError(
                    f"le bloc COPY '{skipping_copy}' porte des donnees ; "
                    "les supprimer en silence ferait une base incomplete. "
                    "Traiter ce schema explicitement avant de restaurer."
                )
            continue

        if in_copy:
            # Dans un bloc de donnees : rien n'est filtre, jamais. Seul un
            # `\.` seul sur sa ligne le termine.
            yield line
            if line.rstrip("\r\n") == "\\.":
                in_copy = False
            continue

        match = _COPY_START.match(line)
        if match:
            target = match.group("target").replace('"', "")
            schema = target.split(".")[0] if "." in target else "public"
            if schema in _DROP_SCHEMAS:
                skipping_copy = target
                dropped += 1
                stats["dropped"] = dropped
            else:
                in_copy = True
                yield line
            continue

        out = rewrite_line(line)
        if out is None:
            dropped += 1
            stats["dropped"] = dropped
        else:
            yield out

    if in_copy:
        raise ValueError(
            "dump tronque : un bloc COPY n'est jamais ferme par '\\.' -- "
            "l'export est incomplet, ne pas le restaurer"
        )


def rewrite_dump(lines: Iterable[str]) -> tuple[list[str], int]:
    """Variante non paresseuse, pour les tests et les petits dumps.

    Renvoie ``(lignes_conservees, nombre_de_lignes_retirees)``.
    """
    stats: dict = {}
    kept = list(iter_rewrite(lines, stats))
    return kept, stats["dropped"]


def main() -> int:
    # `newline=""` desactive la traduction des fins de ligne DANS LES DEUX
    # SENS. Sans lui, Python ouvre stdin/stdout en mode texte et reecrit tout
    # `\n` en `\r\n` sous Windows : mesure sur le dump reel du 2026-09-10,
    # 87 143 octets ajoutes sur 87 903 lignes, un par ligne, a l'interieur des
    # blocs de donnees compris. Un dump n'est pas du texte a reformater.
    # `surrogateescape` fait transiter tel quel tout octet non UTF-8.
    stdin = io.TextIOWrapper(
        sys.stdin.buffer, encoding="utf-8", newline="", errors="surrogateescape"
    )
    stdout = io.TextIOWrapper(
        sys.stdout.buffer, encoding="utf-8", newline="", errors="surrogateescape"
    )
    stats: dict = {}
    stdout.writelines(iter_rewrite(stdin, stats))
    stdout.flush()
    print(f"lignes retirees : {stats.get('dropped', 0)}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
