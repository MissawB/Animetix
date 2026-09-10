"""Le job de BARRIERE : ce qu'il verifie avant de depenser, et ce qu'il rend.

POURQUOI CE JOB EXISTE.
`export_otaku_adapter.sh` enchainait conversion GGUF, enregistrement des tags
et barriere sur la machine d'entrainement. Cette machine n'existe plus (HF Jobs
est ephemere) et le poste de developpement ne peut pas la remplacer : la
barriere sert DEUX modeles de 17,7 Go pour les comparer, quand ce poste a 8 Go
de VRAM et 16 Go de RAM. Mesure le 2026-09-08 AVANT tout telechargement.

CE QUE CE FICHIER GARDE.
Les trois facons dont ce job pourrait rendre un verdict qui ne veut rien dire :
  - juger avec un autre code que celui qui a entraine ;
  - comparer le fine-tune a un temoin qui n'est pas celui que l'image sert ;
  - avaler le code de sortie de la barriere, rendant un NO-GO indiscernable
    d'un GO.
"""

import ast
import pathlib
import types

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
HF_DIR = ROOT / "scripts" / "deploy" / "huggingface"
BARRIER = HF_DIR / "barrier_job_entrypoint.py"
TRAINING_ENTRY = HF_DIR / "hf_job_entrypoint.py"
LAUNCHER = HF_DIR / "launch_otaku_barrier.py"
DOCKERFILE_LLM = ROOT / "deploy" / "Dockerfile.llm"


def _module(path):
    """Charge un script du depot sans l'installer, comme un VRAI module.

    `types.ModuleType` et non `SimpleNamespace` : le code est execute DANS le
    `__dict__` du module, donc remplacer un attribut (`module._run = double`)
    remplace bien la globale que les fonctions du module resolvent. Avec un
    SimpleNamespace construit apres coup, la substitution n'atteint rien -- et
    ce fichier a lance de vrais `ollama pull` avant qu'on s'en apercoive.
    """
    module = types.ModuleType(path.stem)
    module.__file__ = str(path)
    exec(
        compile(path.read_text(encoding="utf-8"), str(path), "exec"), module.__dict__
    )  # noqa: S102
    return module


def _function_sources(path, names):
    source = path.read_text(encoding="utf-8")
    tree = ast.parse(source)
    return {
        node.name: ast.get_source_segment(source, node)
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name in names
    }


# --- La provenance : deux copies, tenues egales -----------------------------


@pytest.mark.parametrize("name", ["iter_code_files", "code_digest"])
def test_the_provenance_helpers_are_byte_identical_to_the_training_entrypoint(name):
    """`hf jobs uv run` ne televerse QU'UN fichier : ce job ne peut rien
    importer du depot avant d'avoir telecharge le code, et ne peut pas
    telecharger le code sans savoir en verifier l'empreinte. La copie est le
    prix de cet oeuf-et-poule -- ce test en est le loyer.

    Deux empreintes calculees par deux regles differentes ne gardent rien : le
    job de barriere approuverait un code que le job d'entrainement aurait
    refuse, ou l'inverse, et personne ne saurait lequel croire.
    """
    training = _function_sources(TRAINING_ENTRY, {name})[name]
    barrier = _function_sources(BARRIER, {name})[name]
    assert barrier == training, (
        f"`{name}` a divergé entre les deux points d'entrée. Les deux jobs "
        "verifieraient des choses differentes en croyant faire pareil."
    )


def test_the_entrypoint_is_pure_ascii():
    """`hf jobs uv run` lit le script avec `open(path, 'r')` sans encodage,
    donc dans la locale du poste (cp1252 ici). Un accent partirait deforme,
    SANS ERREUR -- et le job tournerait sur un fichier mojibake."""
    text = BARRIER.read_text(encoding="utf-8")
    offenders = sorted({char for char in text if ord(char) > 126})
    assert not offenders, f"caracteres non-ASCII dans {BARRIER.name} : {offenders}"


def test_a_code_directory_without_the_recipe_is_refused(tmp_path):
    """Deux repertoires VIDES ont la meme empreinte. Sans ce refus, le garde
    approuverait un televersement qui n'a rien televerse."""
    barrier = _module(BARRIER)
    (tmp_path / "held_out.py").write_text("x = 1", encoding="utf-8")
    with pytest.raises(SystemExit):
        barrier.code_digest(tmp_path)


# --- Les variables : aucun repli --------------------------------------------


@pytest.mark.parametrize("value", [None, "", "   "])
def test_a_missing_variable_is_refused_and_named(value):
    """Un defaut silencieux ferait comparer le fine-tune a un tag que l'image
    ne sert plus. Le verdict porterait alors sur le mauvais temoin -- et rien,
    dans le log, ne le dirait."""
    barrier = _module(BARRIER)
    environ = {} if value is None else {"OLLAMA_MODEL": value}
    with pytest.raises(SystemExit) as caught:
        barrier._required(environ, "OLLAMA_MODEL")
    assert "OLLAMA_MODEL" in str(caught.value)


def test_the_entrypoint_declares_no_ml_stack():
    """La barriere PARLE a Ollama par HTTP, elle ne charge aucun modele.
    Tirer torch ici ferait payer plusieurs minutes de resolution et 3 Go de
    roues a chaque lancement, pour rien."""
    header = BARRIER.read_text(encoding="utf-8").split('"""', 1)[0]
    # La LISTE, pas le bloc de commentaires. Trouve en ecrivant ce test : le
    # commentaire dit "Ajouter torch ici ferait payer 3 Go de roues pour rien",
    # et une recherche sur le bloc entier rougissait sur sa propre explication.
    declared = header[header.index("dependencies = [") : header.index("# ]")]
    for heavy in ("torch", "transformers", "trl", "peft", "bitsandbytes"):
        assert heavy not in declared, (
            f"{heavy} est declare dans le bloc PEP 723 de la barriere, qui "
            "n'en a pas besoin."
        )
    assert "huggingface-hub==" in declared, "le client du Hub n'est pas epingle"


# --- L'enregistrement des tags ----------------------------------------------


class _Recorder:
    """Un faux `ollama` : enregistre les appels, rend ce qu'on lui dit."""

    def __init__(self, effective):
        self.calls = []
        self._effective = effective

    def __call__(self, argv, **kwargs):
        self.calls.append(list(argv))
        text = ""
        if argv[:2] == ["ollama", "show"]:
            text = self._effective[argv[2]]
        return types.SimpleNamespace(returncode=0, stdout=text, stderr="")


def _register(monkeypatch, tmp_path, effective):
    barrier = _module(BARRIER)
    modelfile = _module(ROOT / "scripts" / "training" / "ollama_modelfile.py")
    recorder = _Recorder(effective)
    barrier._run = recorder
    barrier.register_tags(
        modelfile, "base:27b", "otaku-base:27b", "/x/a.gguf", tmp_path
    )
    return recorder


def test_the_registration_pulls_then_creates_then_re_reads(tmp_path, monkeypatch):
    """Meme sequence que register_otaku_tag.sh, et pour les memes raisons :
    `pull` avant `create` (c'est le motif de deploy/Dockerfile.llm), puis on
    RELIT ce qui a ete enregistre."""
    modelfile = _module(ROOT / "scripts" / "training" / "ollama_modelfile.py")
    effective = {
        "base:27b": modelfile.stock_modelfile("base:27b"),
        "otaku-base:27b": modelfile.finetune_modelfile("base:27b", "/x/a.gguf"),
    }
    recorder = _register(monkeypatch, tmp_path, effective)
    verbs = [call[1] for call in recorder.calls]
    assert verbs == ["pull", "create", "show", "create", "show"], verbs
    assert recorder.calls[0] == ["ollama", "pull", "base:27b"]


def test_a_witness_carrying_an_adapter_is_refused(tmp_path, monkeypatch):
    """Un temoin adapte rendrait « zero divergence », et la barriere conclurait
    a un fine-tune inerte alors que les DEUX cotes le seraient."""
    modelfile = _module(ROOT / "scripts" / "training" / "ollama_modelfile.py")
    effective = {
        "base:27b": modelfile.finetune_modelfile("base:27b", "/x/a.gguf"),
        "otaku-base:27b": modelfile.finetune_modelfile("base:27b", "/x/a.gguf"),
    }
    with pytest.raises(SystemExit) as caught:
        _register(monkeypatch, tmp_path, effective)
    assert "base:27b" in str(caught.value)


def test_a_finetune_without_its_adapter_is_refused(tmp_path, monkeypatch):
    """`ollama create` sort en 0 sur un Modelfile dont le quoting a avale la
    ligne ADAPTER. Le tag existe alors et sert la BASE NUE sous un autre nom --
    ce que la barriere ne lirait que comme « zero divergence »."""
    modelfile = _module(ROOT / "scripts" / "training" / "ollama_modelfile.py")
    effective = {
        "base:27b": modelfile.stock_modelfile("base:27b"),
        "otaku-base:27b": modelfile.stock_modelfile("base:27b"),
    }
    with pytest.raises(SystemExit) as caught:
        _register(monkeypatch, tmp_path, effective)
    assert "otaku-base:27b" in str(caught.value)


def test_a_swallowed_template_is_refused(tmp_path, monkeypatch):
    """Sans cadre ChatML, le modele genere jusqu'au bout de sa fenetre et le
    client abandonne a 90 s avec zero token -- que la barriere imputerait a
    l'adaptateur."""
    effective = {
        "base:27b": "FROM base:27b\n",
        "otaku-base:27b": "FROM base:27b\nADAPTER /x/a.gguf\n",
    }
    with pytest.raises(SystemExit):
        _register(monkeypatch, tmp_path, effective)


# --- Le verdict remonte tel quel --------------------------------------------


@pytest.mark.parametrize("code", [0, 1, 2, 3])
def test_the_barrier_exit_code_is_returned_unchanged(code):
    """LE code de sortie EST le verdict. Le remplacer par 0 rendrait un NO-GO
    indiscernable d'un GO dans l'etat du job -- exactement la panne que la
    quarantaine existe pour empecher, un cran plus haut.

    EXECUTE plutot que lu : une version anterieure de ce test cherchait la
    chaine `barrier.returncode` parmi les `return` de `main`, ce qui aurait
    survecu a un `return 0 if code == 1 else code`."""
    barrier = _module(BARRIER)
    seen = {}

    def fake_runner(command, env=None):
        seen["command"] = command
        seen["env"] = env
        return types.SimpleNamespace(returncode=code)

    got = barrier.run_barrier(
        "/code", "base:27b", "otaku-base:27b", "/h.jsonl", runner=fake_runner
    )
    assert got == code


def test_the_barrier_subprocess_can_import_its_sibling_modules():
    """`evaluate_otaku_adapter.py` fait `from held_out import ...`, un import
    FRERE. Le point d'entree de l'entrainement s'en sort sans rien poser parce
    qu'il execute EN PROCESSUS (`runpy`) apres un `sys.path.insert` ; un
    sous-processus n'herite pas de `sys.path`.

    MESURE sur le job 6a9fbb5f (2026-09-08) : `ModuleNotFoundError: No module
    named 'held_out'`, APRES l'installation d'Ollama et le pull des 17,7 Go --
    au moment le plus cher du job."""
    barrier = _module(BARRIER)
    seen = {}

    def fake_runner(command, env=None):
        seen["command"] = command
        seen["env"] = env
        return types.SimpleNamespace(returncode=0)

    barrier.run_barrier(
        "/code/dir", "base:27b", "otaku-base:27b", "/h.jsonl", runner=fake_runner
    )
    assert seen["env"] is not None, "le sous-processus part sans environnement"
    assert seen["env"].get("PYTHONPATH") == "/code/dir", (
        "PYTHONPATH ne designe pas le repertoire du code telecharge : les "
        f"imports freres de la barriere echoueront. Vu : {seen['env'].get('PYTHONPATH')}"
    )
    assert "--stock" in seen["command"] and "base:27b" in seen["command"]
    assert "otaku-base:27b" in seen["command"]
    assert "/h.jsonl" in seen["command"]


# --- Le lanceur : les valeurs viennent du Dockerfile, sans repli ------------


def test_the_launcher_reads_the_witness_from_the_image_not_from_a_default():
    """La barriere doit comparer le fine-tune au modele que l'IMAGE sert.
    `evaluate_otaku_adapter.py` sait le lire, mais seulement quand le
    Dockerfile est a portee -- or le job ne recoit que des `*.py`. Il
    retomberait sur son repli avec un avertissement que 40 min de log noient."""
    launcher = _module(LAUNCHER)
    assert launcher.dockerfile_arg("OLLAMA_MODEL") == "qwen3.8:27b"
    assert launcher.dockerfile_arg("OLLAMA_VERSION") == "0.32.15"


def test_the_launcher_refuses_an_arg_the_image_no_longer_declares(tmp_path):
    """AUCUN repli ici, et c'est deliberé : un repli n'epinglerait qu'une
    valeur perimee dans un job qu'on paie."""
    launcher = _module(LAUNCHER)
    empty = tmp_path / "Dockerfile.llm"
    empty.write_text("FROM scratch\n", encoding="utf-8")
    with pytest.raises(SystemExit) as caught:
        launcher.dockerfile_arg("OLLAMA_MODEL", dockerfile=empty)
    assert "OLLAMA_MODEL" in str(caught.value)


def test_every_job_variable_is_on_the_whitelist():
    """Le reste du `.env` -- jetons compris -- ne doit jamais partir."""
    launcher = _module(LAUNCHER)
    env = launcher.build_job_env(
        code_repo="r",
        revision="v",
        digest="d",
        git_sha="s",
        quarantine="q",
        ollama_version="1",
        stock_tag="t",
        workdir="/w",
    )
    assert set(env) <= set(launcher.JOB_ENV_KEYS)
    assert env["OTAKU_QUARANTINE_REPO"] == "q"
    assert env["OLLAMA_MODEL"] == "t"


def test_the_entrypoint_is_the_last_argument_of_the_command():
    """`script_args` est `nargs='...'` dans le CLI : tout ce qui suit le script
    lui serait passe en argument au lieu d'etre lu comme option du job."""
    launcher = _module(LAUNCHER)
    env = launcher.build_job_env(
        code_repo="r",
        revision="v",
        digest="d",
        git_sha="s",
        quarantine="q",
        ollama_version="1",
        stock_tag="t",
    )
    command = launcher.build_command(
        "hf", flavor="l40sx1", timeout="2h", detach=True, job_env=env
    )
    assert command[-1].endswith("barrier_job_entrypoint.py")
    assert "--secrets" in command and "HF_TOKEN" in command
    for key in env:
        assert any(part.startswith(f"{key}=") for part in command), key


def test_the_quarantine_is_derived_not_retyped():
    """Le nom de la quarantaine se derive du canonique par le meme code que la
    recette. Recopie, il divergerait au premier renommage -- et la barriere
    irait chercher son GGUF dans un depot que personne n'alimente."""
    source = LAUNCHER.read_text(encoding="utf-8")
    assert "from hub_repos import quarantine_repo" in source
    assert (
        "-quarantine" not in source
    ), "le suffixe de quarantaine est de nouveau ecrit en dur dans le lanceur"


def test_the_dirty_guard_watches_the_barrier_entrypoint_too():
    """`hf jobs uv run` televerse le point d'entree DEPUIS LE DISQUE.

    Le garde d'origine ne surveillait que `scripts/training` et le point
    d'entree d'ENTRAINEMENT : une modification non commitee de celui de la
    barriere serait partie dans le job pendant que le SHA annonce annonce
    autre chose. La provenance serait restee exacte et serait devenue un
    mensonge.
    """
    launcher = _module(LAUNCHER)
    seen = []

    def fake_git(*args):
        seen.append(args)
        return ""

    launcher._training.dirty_training_sources(
        fake_git,
        extra_paths=("scripts/deploy/huggingface/barrier_job_entrypoint.py",),
    )
    assert seen, "le garde n'interroge plus git"
    assert "scripts/deploy/huggingface/barrier_job_entrypoint.py" in seen[0], (
        "le point d'entree de la barriere n'est pas surveille : une version "
        f"modifiee partirait en silence. Chemins interroges : {seen[0]}"
    )


def test_the_barrier_launcher_actually_passes_that_extra_path():
    """La capacite ne sert a rien si le lanceur ne s'en sert pas."""
    source = LAUNCHER.read_text(encoding="utf-8")
    assert "extra_paths=" in source
    assert "barrier_job_entrypoint.py" in source.split("extra_paths=", 1)[1][:200]


# --- zstd : la dependance que l'image n'a pas -------------------------------


def test_zstd_is_installed_before_ollama(monkeypatch):
    """MESURE : le premier job de barriere (6a9fba87, 2026-09-08) est mort
    ici en une minute. `ghcr.io/astral-sh/uv:python3.12-bookworm` ne porte pas
    zstd, et l'installateur d'Ollama rend
    `ERROR: This version requires zstd for extraction`.

    L'ORDRE est la garantie : installer zstd APRES coup ne repare rien."""
    barrier = _module(BARRIER)
    calls = []
    barrier._run = lambda argv, **kw: calls.append(list(argv))
    barrier.shutil = types.SimpleNamespace(which=lambda name: None)
    barrier.install_ollama("0.32.15")
    flat = [" ".join(call) for call in calls]
    assert any("zstd" in line for line in flat), f"zstd n'est jamais installe : {flat}"
    zstd = next(i for i, line in enumerate(flat) if "install -y" in line)
    ollama = next(i for i, line in enumerate(flat) if "ollama.com/install.sh" in line)
    assert zstd < ollama, f"zstd est installe APRES Ollama, donc trop tard : {flat}"


def test_zstd_installation_is_skipped_when_already_present():
    """Idempotent, et ce n'est pas du confort : sur une image qui porte deja
    zstd -- ou qui n'a pas apt -- lancer `apt-get` sans raison ferait echouer
    un job qui pouvait tourner."""
    barrier = _module(BARRIER)
    calls = []
    barrier._run = lambda argv, **kw: calls.append(list(argv))
    barrier.shutil = types.SimpleNamespace(which=lambda name: "/usr/bin/zstd")
    barrier.ensure_zstd()
    assert calls == [], f"apt-get lance alors que zstd est present : {calls}"
