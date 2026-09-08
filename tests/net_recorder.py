"""Compte les connexions TCP reelles d'une execution de tests, sans les bloquer.

Greffon pytest OPT-IN, jamais actif par defaut :

    python -m pytest tests/api -q -p tests.net_recorder

A quoi il sert. Une suite unitaire qui ouvre de vraies connexions ne mesure
pas ce qu'elle croit : elle passe quand l'environnement repond et echoue
ailleurs, et un mock qui n'atteint pas son site d'appel reste invisible. Cet
outil rend le fait observable au lieu de le deduire.

Il ne bloque pas, deliberement. Un bloqueur casse la COLLECTE : mesure du
2026-09-08, l'import des modules de test ouvre deja une connexion vers Ollama
(`::1:11434`), donc lever a cet instant rend un INTERNALERROR au lieu d'un
rapport. Enregistrer laisse la suite se derouler et livre le compte complet.

Resultat de l'audit du 2026-09-08 sur les quatre fichiers soupconnes
(`test_suwayomi_api`, `test_manga_favorites_api`, `test_core_coverage_extra`,
`test_manga_tasks`) : 53 tests verts, **une seule** connexion reelle, vers
Ollama a la collecte, et **zero vers Suwayomi** (`4567`).
"""

import collections
import socket

_real_connect = socket.socket.connect
ATTEMPTS: "collections.Counter[tuple[str, object]]" = collections.Counter()


def _record(self, address, *args, **kwargs):
    try:
        host, port = address[0], address[1]
    except (TypeError, IndexError):
        host, port = str(address), "?"
    ATTEMPTS[(host, port)] += 1
    return _real_connect(self, address, *args, **kwargs)


def pytest_configure(config):
    socket.socket.connect = _record


def pytest_unconfigure(config):
    socket.socket.connect = _real_connect
    print("\n=== CONNEXIONS RESEAU REELLES TENTEES ===")
    if not ATTEMPTS:
        print("  aucune")
        return
    for (host, port), count in ATTEMPTS.most_common():
        print(f"  {count:5d}  {host}:{port}")
