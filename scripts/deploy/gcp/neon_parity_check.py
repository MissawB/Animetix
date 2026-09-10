"""Compare le nombre de lignes de chaque table : dump Cloud SQL contre Neon.

La comparaison se fait dump contre Neon, et non Cloud SQL contre Neon : le mot
de passe de production est inaccessible (classifieur), et c'est de toute facon
l'invariant qui compte -- ce qui a ete exporte doit se retrouver a l'identique.
"""

import io
import json
import re
import sys
import urllib.request

# Chemins fournis a l'appel : ce script ne connait aucun repertoire en dur.
#   python parite.py <dump.sql> <fichier.env> [NEON_BRANCH_URL]
# Le fichier .env porte des lignes CLE="valeur" ; les guillemets sont
# obligatoires, sans quoi le `&` des chaines Neon casse un `source` shell.

COPY = re.compile(r"^\s*COPY\s+(?P<t>[\w.\"]+)\s*\(.*FROM\s+stdin\s*;", re.IGNORECASE)
TERMINATOR = "\\."


def compter_dump(chemin: str) -> dict:
    compte, cur, n = {}, None, 0
    with io.open(chemin, encoding="utf-8", newline="", errors="surrogateescape") as fh:
        for line in fh:
            if cur is not None:
                if line.rstrip("\r\n") == TERMINATOR:
                    compte[cur] = n
                    cur, n = None, 0
                else:
                    n += 1
                continue
            m = COPY.match(line)
            if m:
                cur = m.group("t").replace('"', "")
                n = 0
    if cur is not None:
        raise SystemExit(f"dump tronque : bloc {cur} jamais ferme")
    return compte


def requete(sql: str, url: str):
    host = url.split("@")[1].split("/")[0]
    req = urllib.request.Request(
        f"https://{host}/sql",
        data=json.dumps({"query": sql, "params": []}).encode(),
        headers={
            "Content-Type": "application/json",
            "Neon-Connection-String": url,
            "Neon-Raw-Text-Output": "true",
            "Neon-Array-Mode": "true",
        },
    )
    return json.load(urllib.request.urlopen(req, timeout=300)).get("rows", [])


def main() -> int:
    if len(sys.argv) < 3:
        raise SystemExit(
            "usage: neon_parity_check.py <dump.sql> <fichier.env> [CLE_URL]"
        )
    chemin_dump, chemin_env = sys.argv[1], sys.argv[2]
    cle = sys.argv[3] if len(sys.argv) > 3 else "NEON_BRANCH_URL"

    env = {}
    for line in io.open(chemin_env, encoding="utf-8"):
        k, _, v = line.strip().partition("=")
        if k:
            env[k] = v.strip('"')
    url = env[cle]

    dump = compter_dump(chemin_dump)
    print(f"blocs COPY dans le dump : {len(dump)}")

    tables = sorted(t for t in dump if not t.startswith("google_ml."))
    ignores = {t: dump[t] for t in dump if t.startswith("google_ml.")}

    union = " UNION ALL ".join(
        f"select '{t}' as t, count(*)::text as c from {t}" for t in tables
    )
    neon = {r[0]: int(r[1]) for r in requete(union, url)}

    ecarts = []
    total_d = total_n = 0
    for t in tables:
        d, nb = dump[t], neon.get(t)
        total_d += d
        total_n += nb or 0
        if d != nb:
            ecarts.append((t, d, nb))

    print(f"tables comparees        : {len(tables)}")
    print(f"lignes dans le dump     : {total_d}")
    print(f"lignes dans Neon        : {total_n}")
    print(f"blocs google_ml ignores : {ignores}")

    if ecarts:
        print("\n!!! ECARTS !!!")
        for t, d, nb in ecarts:
            print(f"  {t:45s} dump={d}  neon={nb}")
        return 1

    print(f"\nPARITE EXACTE sur les {len(tables)} tables.")
    # les cinq plus grosses, pour donner une echelle au resultat
    for t in sorted(tables, key=lambda x: -dump[x])[:5]:
        print(f"  {t:45s} {dump[t]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
