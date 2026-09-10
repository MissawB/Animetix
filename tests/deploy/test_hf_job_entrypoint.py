"""Le point d'entree HF Jobs, et le garde qui empeche d'entrainer du code perime.

`hf jobs uv run` televerse UNIQUEMENT le fichier nomme (mesure dans
huggingface_hub 0.36.2, `HfApi._create_uv_command_env_and_secrets` :
`with open(script_path, "r") as f` puis un seul `upload_file`). Le job le
recupere dans `/tmp/script.py` et rien d'autre n'existe a cote. Les quatre
modules freres de `train_otaku_qwen38.py` doivent donc voyager autrement.

Ils voyagent par un depot de code sur le Hub -- ce qui introduit UNE PIECE
MOBILE : un depot perime ferait entrainer une ancienne recette, en silence,
pendant 25 heures. Les tests de ce fichier existent pour que ce decalage-la
soit IMPOSSIBLE a rater, et ils sont ecrits de sorte qu'un garde neutralise
fasse rougir quelque chose.
"""

import ast
import hashlib
import os
import pathlib
import re
import shutil

import pytest

from scripts.deploy.huggingface import hf_job_entrypoint as ep

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
TRAINING_DIR = REPO_ROOT / "scripts" / "training"
ENTRYPOINT_PATH = pathlib.Path(ep.__file__)


@pytest.fixture(autouse=True)
def _restore_cwd():
    """`main()` fait un `chdir` : aucune fuite d'etat entre les tests."""
    before = os.getcwd()
    try:
        yield
    finally:
        os.chdir(before)


def _make_code_dir(root: pathlib.Path, files: dict) -> pathlib.Path:
    root.mkdir(parents=True, exist_ok=True)
    for name, content in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content if isinstance(content, bytes) else content.encode())
    return root


MINIMAL = {
    ep.TRAINING_SCRIPT: b"print('train')\n",
    "held_out.py": b"HELD = 1\n",
}


# --------------------------------------------------------------------------
# L'empreinte : elle doit dependre du CONTENU, pas d'un nom ni d'une presence.
# --------------------------------------------------------------------------


def test_digest_changes_when_a_single_byte_of_a_module_changes(tmp_path):
    """Un garde qui ne regarderait que les noms de fichiers passerait ici."""
    a = _make_code_dir(tmp_path / "a", MINIMAL)
    b = _make_code_dir(tmp_path / "b", dict(MINIMAL, **{"held_out.py": b"HELD = 2\n"}))
    assert ep.code_digest(a) != ep.code_digest(b)


def test_digest_is_stable_for_identical_content(tmp_path):
    a = _make_code_dir(tmp_path / "a", MINIMAL)
    b = _make_code_dir(tmp_path / "b", MINIMAL)
    assert ep.code_digest(a) == ep.code_digest(b)


def test_digest_changes_when_a_module_disappears(tmp_path):
    """`upload_folder` n'efface rien tout seul : un module supprime en local
    survit dans le depot de code. Le job le telechargerait et l'importerait."""
    a = _make_code_dir(tmp_path / "a", MINIMAL)
    b = _make_code_dir(tmp_path / "b", MINIMAL)
    (b / "held_out.py").unlink()
    assert ep.code_digest(a) != ep.code_digest(b)


def test_digest_changes_when_a_module_appears(tmp_path):
    a = _make_code_dir(tmp_path / "a", MINIMAL)
    b = _make_code_dir(tmp_path / "b", dict(MINIMAL, **{"intrus.py": b"x = 1\n"}))
    assert ep.code_digest(a) != ep.code_digest(b)


def test_digest_changes_when_content_moves_between_files(tmp_path):
    a = _make_code_dir(
        tmp_path / "a", {ep.TRAINING_SCRIPT: b"AB\n", "held_out.py": b"C\n"}
    )
    b = _make_code_dir(
        tmp_path / "b", {ep.TRAINING_SCRIPT: b"A\n", "held_out.py": b"BC\n"}
    )
    assert ep.code_digest(a) != ep.code_digest(b)


def test_digest_changes_when_a_module_is_merely_renamed(tmp_path):
    """Le NOM doit entrer dans l'empreinte.

    Ce cas est le seul qui le prouve : les longueurs et l'ordre trie sont
    identiques des deux cotes, donc une empreinte qui ne hacherait que les
    octets rendrait la meme valeur. Et le cas est reel -- `held_out.py`
    renomme, c'est `from held_out import ...` qui explose apres le
    telechargement, dans le job."""
    a = _make_code_dir(
        tmp_path / "a", {ep.TRAINING_SCRIPT: b"T\n", "held_out.py": b"X\n"}
    )
    b = _make_code_dir(
        tmp_path / "b", {ep.TRAINING_SCRIPT: b"T\n", "aeld_out.py": b"X\n"}
    )
    assert ep.code_digest(a) != ep.code_digest(b)


def test_digest_ignores_pycache(tmp_path):
    """`scripts/training/__pycache__` existe en local et jamais dans le job."""
    a = _make_code_dir(tmp_path / "a", MINIMAL)
    b = _make_code_dir(
        tmp_path / "b", dict(MINIMAL, **{"__pycache__/held_out.pyc.py": b"junk\n"})
    )
    assert ep.code_digest(a) == ep.code_digest(b)


def test_digest_refuses_a_directory_without_the_training_script(tmp_path):
    """Un telechargement vide rendrait la MEME empreinte des deux cotes si on
    hachait le vide : les deux cotes refusent avant d'en arriver la."""
    empty = _make_code_dir(tmp_path / "empty", {"held_out.py": b"x\n"})
    with pytest.raises(ep.CodeDriftError):
        ep.code_digest(empty)


# --------------------------------------------------------------------------
# Le garde : un depot de code desynchronise ARRETE le job.
# --------------------------------------------------------------------------


def _env(code_dir_digest, **overrides):
    env = {
        "OTAKU_CODE_REPO": "MissawB/otaku-training-code",
        "OTAKU_CODE_REVISION": "0123456789abcdef0123456789abcdef01234567",
        "OTAKU_CODE_DIGEST": code_dir_digest,
        "OTAKU_CODE_GIT_SHA": "cafebabecafebabecafebabecafebabecafebabe",
        "HF_TOKEN": "hf_dummy",
    }
    env.update(overrides)
    return env


class _Downloader:
    def __init__(self, path):
        self.path = str(path)
        self.calls = []

    def __call__(self, **kwargs):
        self.calls.append(kwargs)
        return self.path


class _Runner:
    def __init__(self):
        self.calls = []

    def __call__(self, script_path):
        self.calls.append(script_path)


def test_a_desynchronised_code_repo_stops_the_job(tmp_path):
    """LE test. Le depot de code contient une AUTRE recette que celle mesuree
    par le lanceur : le job doit mourir avant toute allocation de GPU."""
    local = _make_code_dir(tmp_path / "local", MINIMAL)
    stale = _make_code_dir(
        tmp_path / "stale", dict(MINIMAL, **{"held_out.py": b"HELD = 999\n"})
    )
    runner = _Runner()

    with pytest.raises(ep.CodeDriftError) as excinfo:
        ep.main(
            environ=_env(ep.code_digest(local), OTAKU_WORKDIR=str(tmp_path / "wd")),
            downloader=_Downloader(stale),
            runner=runner,
        )

    assert runner.calls == [], "l'entrainement a demarre malgre le decalage"
    message = str(excinfo.value)
    assert ep.code_digest(stale) in message and ep.code_digest(local) in message


def test_matching_code_runs_the_training_script(tmp_path):
    local = _make_code_dir(tmp_path / "local", MINIMAL)
    remote = _make_code_dir(tmp_path / "remote", MINIMAL)
    runner = _Runner()

    ep.main(
        environ=_env(ep.code_digest(local), OTAKU_WORKDIR=str(tmp_path / "wd")),
        downloader=_Downloader(remote),
        runner=runner,
    )

    assert runner.calls == [str(remote / ep.TRAINING_SCRIPT)]


def test_the_downloaded_code_directory_is_importable_by_the_training_script(tmp_path):
    """Les imports FRERES (`from held_out import ...`) n'ont lieu que si le
    repertoire telecharge est sur sys.path AVANT l'execution."""
    remote = _make_code_dir(tmp_path / "remote", MINIMAL)
    seen = {}

    def runner(script_path):
        import sys

        seen["path"] = list(sys.path)

    ep.main(
        environ=_env(ep.code_digest(remote), OTAKU_WORKDIR=str(tmp_path / "wd")),
        downloader=_Downloader(remote),
        runner=runner,
    )
    assert str(remote) in seen["path"]


def test_the_revision_it_downloads_is_the_one_the_launcher_pinned(tmp_path):
    """Sans `revision=`, `snapshot_download` prend `main` -- donc le code
    televerse par le PROCHAIN lancement, pas par celui-ci."""
    remote = _make_code_dir(tmp_path / "remote", MINIMAL)
    downloader = _Downloader(remote)

    ep.main(
        environ=_env(ep.code_digest(remote), OTAKU_WORKDIR=str(tmp_path / "wd")),
        downloader=downloader,
        runner=_Runner(),
    )

    (call,) = downloader.calls
    assert call["revision"] == "0123456789abcdef0123456789abcdef01234567"
    assert call["repo_id"] == "MissawB/otaku-training-code"
    assert call["repo_type"] == "dataset"


@pytest.mark.parametrize(
    "missing",
    [
        "OTAKU_CODE_REPO",
        "OTAKU_CODE_REVISION",
        "OTAKU_CODE_DIGEST",
        "OTAKU_CODE_GIT_SHA",
    ],
)
def test_a_missing_provenance_variable_stops_the_job(tmp_path, missing):
    """Aucun repli silencieux : pas de `main`, pas de `os.getenv(..., "")`."""
    remote = _make_code_dir(tmp_path / "remote", MINIMAL)
    env = _env(ep.code_digest(remote), OTAKU_WORKDIR=str(tmp_path / "wd"))
    del env[missing]
    runner = _Runner()

    with pytest.raises(SystemExit) as excinfo:
        ep.main(environ=env, downloader=_Downloader(remote), runner=runner)

    assert missing in str(excinfo.value)
    assert runner.calls == []


@pytest.mark.parametrize(
    "blank", ["OTAKU_CODE_REPO", "OTAKU_CODE_REVISION", "OTAKU_CODE_DIGEST"]
)
def test_a_blank_provenance_variable_stops_the_job(tmp_path, blank):
    """`--env OTAKU_CODE_REVISION=` pose la variable A VIDE : presente et
    inutile. Une variable vide n'est pas un choix."""
    remote = _make_code_dir(tmp_path / "remote", MINIMAL)
    env = _env(ep.code_digest(remote), OTAKU_WORKDIR=str(tmp_path / "wd"))
    env[blank] = "   "
    runner = _Runner()

    with pytest.raises(SystemExit):
        ep.main(environ=env, downloader=_Downloader(remote), runner=runner)
    assert runner.calls == []


def test_it_chdirs_into_an_absolute_writable_workdir(tmp_path):
    """`output_dir="otaku-qwen38-27b-adapter"` et le jeu retenu sont des
    chemins RELATIFS : ils atterrissent dans le cwd du job, dont personne ne
    sait ce qu'il vaut. On le choisit."""
    remote = _make_code_dir(tmp_path / "remote", MINIMAL)
    workdir = tmp_path / "wd"
    seen = {}

    def runner(script_path):
        seen["cwd"] = os.getcwd()

    ep.main(
        environ=_env(ep.code_digest(remote), OTAKU_WORKDIR=str(workdir)),
        downloader=_Downloader(remote),
        runner=runner,
    )

    assert pathlib.Path(seen["cwd"]).resolve() == workdir.resolve()
    assert pathlib.Path(seen["cwd"]).is_absolute()


def test_the_workdir_has_a_default_that_is_absolute():
    assert pathlib.PurePosixPath(ep.DEFAULT_WORKDIR).is_absolute()


# --------------------------------------------------------------------------
# Le fichier lui-meme : ce que `hf jobs uv run` en fera.
# --------------------------------------------------------------------------


def test_the_entrypoint_is_pure_ascii():
    """MESURE : `_create_uv_command_env_and_secrets` lit le script avec
    `open(script_path, "r")`, SANS encoding -- donc en cp1252 sur ce poste
    (`locale.getpreferredencoding(False)` == 'cp1252', mesure le 2026-09-01).
    Un « e accent aigu » ecrit en UTF-8 (0xC3 0xA9) y est decode « Ã© » puis
    re-encode en UTF-8 : le job recoit un fichier different de celui du
    depot, sans une erreur. Le seul moyen sur est que le fichier n'ait aucun
    octet au-dessus de 127."""
    raw = ENTRYPOINT_PATH.read_bytes()
    offending = [(i, b) for i, b in enumerate(raw) if b > 127]
    assert not offending, (
        f"{len(offending)} octet(s) non-ASCII dans {ENTRYPOINT_PATH.name}, "
        f"premier a l'offset {offending[0][0] if offending else '-'} : "
        "`hf jobs uv run` les lit en cp1252 et televerse un autre fichier."
    )


def _pep723_dependencies(path: pathlib.Path) -> set:
    text = path.read_text(encoding="utf-8")
    block = re.search(r"# /// script\n(.*?)# ///", text, re.S)
    assert block, f"aucun bloc PEP 723 dans {path.name}"
    body = "\n".join(
        line[2:] if line.startswith("# ") else line[1:]
        for line in block.group(1).splitlines()
    )
    deps = re.search(r"dependencies = \[(.*?)\]", body, re.S)
    assert deps, f"aucune cle `dependencies` dans le bloc PEP 723 de {path.name}"
    return {m.group(1) for m in re.finditer(r'"([^"]+)"', deps.group(0))}


def _requirement_name(spec: str) -> str:
    return re.split(r"[<>=!~\[]", spec, 1)[0].strip().lower().replace("_", "-")


def test_the_entrypoint_declares_every_dependency_the_training_script_needs():
    """Le bloc PEP 723 qui compte est celui du fichier LANCE. Celui de
    `train_otaku_qwen38.py` devient inerte des qu'il est importe au lieu
    d'etre lance : uv ne le lit plus. Une dependance qui n'existerait que
    la-bas manquerait au job."""
    entry = {_requirement_name(s) for s in _pep723_dependencies(ENTRYPOINT_PATH)}
    training = {
        _requirement_name(s)
        for s in _pep723_dependencies(TRAINING_DIR / "train_otaku_qwen38.py")
    }
    assert training <= entry, f"absentes du point d'entree : {sorted(training - entry)}"


# Fichiers de `scripts/training/` qui ne partent PAS avec le job, et dont les
# imports n'ont donc pas a figurer dans le bloc PEP 723 du point d'entree.
#
# La premisse du garde ci-dessous -- « tout ce qui vit dans ce repertoire est
# expedie avec le job » -- etait vraie quand il a ete ecrit. Elle ne l'est plus :
# `run_gold_set_comparison.py` (2026-09-09) est un harnais de MESURE. Il vit ici
# parce qu'il importe `answer_quality` et `evaluate_otaku_adapter` en modules
# freres, et le job ne l'importe jamais. Declarer son `gradio_client` ferait
# installer un client Gradio sur chaque entrainement GPU, pour rien.
#
# Ce qui n'a PAS ete fait, et pourquoi : masquer l'import derriere
# `importlib.import_module` aurait fait passer le test en bernant son analyse,
# c'est-a-dire en reintroduisant exactement le defaut qu'il mesure.
#
# Cette liste doit RETRECIR, jamais grandir. L'alternative propre, si elle
# grandit, est de ne scanner que la CLOTURE des imports atteignables depuis le
# point d'entree, au lieu du repertoire entier.
MODULES_HORS_JOB = {"run_gold_set_comparison.py"}


def test_les_modules_exemptes_existent_encore():
    """Une exemption qui ne designe plus rien est une ligne morte qui cacherait
    un vrai fichier fautif portant le meme nom plus tard."""
    perimees = {nom for nom in MODULES_HORS_JOB if not (TRAINING_DIR / nom).exists()}
    assert not perimees, (
        f"exemption(s) qui ne designent plus un fichier : {sorted(perimees)}. "
        "Si le module a ete retire, retirer l'entree."
    )


def test_les_modules_exemptes_ne_sont_pas_importes_par_le_job():
    """LE garde de l'exemption. Elle ne vaut que si le job n'atteint jamais ces
    modules : le jour ou le point d'entree ou un de ses freres importerait le
    harnais, sa dependance redeviendrait due -- et invisible jusqu'a l'heure 25.
    """
    atteignables = [ENTRYPOINT_PATH] + [
        q for q in TRAINING_DIR.glob("*.py") if q.name not in MODULES_HORS_JOB
    ]
    exemptes = {nom.removesuffix(".py") for nom in MODULES_HORS_JOB}
    for source in atteignables:
        tree = ast.parse(source.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            noms = set()
            if isinstance(node, ast.Import):
                noms = {a.name.split(".")[0] for a in node.names}
            elif isinstance(node, ast.ImportFrom) and node.module:
                noms = {node.module.split(".")[0]}
            fautifs = noms & exemptes
            assert not fautifs, (
                f"{source.name} importe {sorted(fautifs)}, qui est exempte du "
                "garde des dependances : son import redevient du."
            )


def test_the_entrypoint_declares_the_dependencies_the_sibling_modules_import():
    """`check_adapter_sane` importe `safetensors`, `base_quantization`
    importe `transformers`. Les deux sont importes APRES `trainer.train()`
    pour le premier -- une absence s'y verrait a l'heure 25."""
    declared = {_requirement_name(s) for s in _pep723_dependencies(ENTRYPOINT_PATH)}
    third_party = set()
    for module in sorted(TRAINING_DIR.glob("*.py")):
        if module.name in MODULES_HORS_JOB:
            continue
        tree = ast.parse(module.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                third_party.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                third_party.add(node.module.split(".")[0])
    # Ce qui n'est ni la stdlib ni un module frere.
    import sys

    siblings = {p.stem for p in TRAINING_DIR.glob("*.py")}
    external = {
        name
        for name in third_party
        if name not in sys.stdlib_module_names and name not in siblings
    }
    missing = {name for name in external if name.replace("_", "-") not in declared}
    assert (
        not missing
    ), f"importees par scripts/training mais non declarees : {sorted(missing)}"


def test_the_pinned_trl_admits_the_max_length_argument():
    """MESURE localement : trl 0.12.1 n'a pas de champ `max_length` dans
    `SFTConfig` (il s'appelle `max_seq_length`), et la recette pose
    `max_length=4096`. Une version <= 0.12 ferait lever `TypeError` -- tot,
    mais apres le pull de 22 Go.

    Ce test lisait un PLANCHER (`>=`). Le bloc epingle desormais des versions
    exactes (voir tests/deploy/test_hf_job_stack_pinning.py et la section
    EPINGLAGE du docstring du point d'entree) : c'est le pin lui-meme qu'on
    lit, et le garde ne peut plus etre satisfait par un plancher qui laisse
    uv choisir."""
    pins = {_requirement_name(s): s for s in _pep723_dependencies(ENTRYPOINT_PATH)}
    spec = pins["trl"]
    match = re.search(r"^trl==(\d+)\.(\d+)", spec)
    assert match, (
        f"la version de trl n'est pas epinglee exactement : {spec!r}. Un "
        "plancher laisse uv resoudre ce qu'il veut."
    )
    major, minor = int(match.group(1)), int(match.group(2))
    assert (major, minor) > (0, 12), (
        f"trl {spec!r} : 0.12.1 est MESURE sans `max_length`, "
        "la recette en a besoin."
    )


def test_the_entrypoint_never_writes_the_training_scripts_output_next_to_the_code():
    """Le repertoire telecharge par `snapshot_download` est dans le cache HF
    (blobs partages, liens symboliques). Ecrire l'adaptateur dedans est une
    mauvaise idee ; le workdir est ailleurs."""
    assert ep.DEFAULT_WORKDIR not in str(TRAINING_DIR)


# --------------------------------------------------------------------------
# La coherence de bout en bout, sur le VRAI contenu de scripts/training.
# --------------------------------------------------------------------------


def test_the_real_training_directory_survives_a_faithful_round_trip(tmp_path):
    """Ce que le lanceur mesure en local et ce que le job mesure apres
    telechargement doivent coincider sur les fichiers REELS."""
    remote = tmp_path / "remote"
    remote.mkdir()
    for path in TRAINING_DIR.glob("*.py"):
        shutil.copy2(path, remote / path.name)

    runner = _Runner()
    ep.main(
        environ=_env(ep.code_digest(TRAINING_DIR), OTAKU_WORKDIR=str(tmp_path / "wd")),
        downloader=_Downloader(remote),
        runner=runner,
    )
    assert runner.calls == [str(remote / ep.TRAINING_SCRIPT)]


def test_one_altered_byte_in_the_real_training_directory_stops_the_job(tmp_path):
    """La mutation du test precedent : le depot de code a UN octet d'ecart."""
    remote = tmp_path / "remote"
    remote.mkdir()
    for path in TRAINING_DIR.glob("*.py"):
        shutil.copy2(path, remote / path.name)
    target = remote / "held_out.py"
    target.write_bytes(target.read_bytes() + b"\n# derive\n")

    runner = _Runner()
    with pytest.raises(ep.CodeDriftError):
        ep.main(
            environ=_env(
                ep.code_digest(TRAINING_DIR), OTAKU_WORKDIR=str(tmp_path / "wd")
            ),
            downloader=_Downloader(remote),
            runner=runner,
        )
    assert runner.calls == []


def test_the_digest_is_a_sha256_hex_string(tmp_path):
    digest = ep.code_digest(_make_code_dir(tmp_path / "a", MINIMAL))
    assert re.fullmatch(r"[0-9a-f]{64}", digest)
    assert digest != hashlib.sha256(b"").hexdigest()
