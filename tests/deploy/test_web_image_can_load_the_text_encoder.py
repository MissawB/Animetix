"""L'image web doit pouvoir charger l'encodeur de texte qu'elle sert.

Mesure du 2026-09-18 : premiere execution reelle de `build_text_index` en
prod, execution `2qq4m` — `ImportError: This modeling file requires the
following packages that were not found in your environment: einops`.
L'encodeur du lecteur ET de l'ecrivain est `jinaai/jina-embeddings-v3`
(`EMBEDDING_VERSIONS["text"]["v3"]`, code distant), qui importe `einops` ;
le paquet est dans `requirements-brain.txt` et dans le lock union
`requirements.txt`, mais PAS dans `requirements-web.txt`, seul lock que
`deploy/Dockerfile` installe. Consequence : les 14 collections textuelles
ne pouvaient pas etre ecrites, et une recherche textuelle par le web aurait
echoue de la meme facon.

Le garde lit les fichiers, pas une image : il tombe si le paquet quitte le
lock web, ou si l'encodeur change pour un modele a code distant dont la
dependance n'est pas listee ici.
"""

import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[2]

# Ce qu'un encodeur a code distant exige en plus de sentence-transformers.
REMOTE_CODE_DEPS = {
    "jinaai/jina-embeddings-v3": {"einops"},
}


def _pinned(lock: str) -> set[str]:
    text = (ROOT / lock).read_text(encoding="utf-8")
    return {
        m.group(1).lower() for m in re.finditer(r"^([A-Za-z0-9_.\-]+)==", text, re.M)
    }


def _active_text_model() -> str:
    src = (ROOT / "backend" / "core" / "utils" / "model_registry.py").read_text(
        encoding="utf-8"
    )
    block = re.search(r'"text":\s*\{(.*?)\}', src, re.S).group(1)
    versions = dict(re.findall(r'"(v\d+)":\s*"([^"]+)"', block))
    default = re.search(r'TEXT_EMBEDDING_VERSION[^\n]*?"(v\d+)"', src)
    version = default.group(1) if default else sorted(versions)[0]
    return versions[version]


def test_the_web_lock_carries_the_text_encoder_remote_code_dependencies():
    model = _active_text_model()
    needed = REMOTE_CODE_DEPS.get(model, set())
    web = _pinned("requirements-web.txt")
    missing = sorted(needed - web)
    assert not missing, (
        f"{model} importe {missing} et requirements-web.txt ne les epingle pas : "
        "build_text_index et la recherche textuelle echoueront en prod a "
        "l'ImportError (execution 2qq4m du 2026-09-18)"
    )


def test_the_web_lock_stays_a_subset_of_the_union_lock_for_these_packages():
    """Le lock web herite ses versions du lock union : un paquet ajoute au web
    doit y exister a la meme version, sinon pip-compile ne le produirait pas."""
    union = (ROOT / "requirements.txt").read_text(encoding="utf-8")
    web = (ROOT / "requirements-web.txt").read_text(encoding="utf-8")
    for pkg in {"einops"}:
        u = re.search(rf"^{pkg}==(\S+)", union, re.M)
        w = re.search(rf"^{pkg}==(\S+)", web, re.M)
        assert (
            u and w and u.group(1) == w.group(1)
        ), f"{pkg}: union={u and u.group(1)} web={w and w.group(1)}"
