"""Le lanceur : ce qu'il televerse, ce qu'il epingle, et ce qu'il refuse.

Le garde anti-derive a DEUX moities et elles vivent dans deux fichiers. Ici on
teste celle qui produit la mesure (empreinte du code televerse, revision
epinglee, arbre de travail propre) ; tests/deploy/test_hf_job_entrypoint.py
teste celle qui la verifie.
"""

import pathlib
import types

import pytest

from scripts.deploy.huggingface import (
    hf_job_entrypoint as ep,
    launch_otaku_training as launcher,
)

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
TRAINING_DIR = REPO_ROOT / "scripts" / "training"

TOKEN = "hf_un_jeton_qui_ne_doit_jamais_apparaitre"


class _FakeApi:
    """Doublure de HfApi : on n'appelle jamais le Hub depuis les tests."""

    def __init__(self, oid="1111111111111111111111111111111111111111"):
        self.oid = oid
        self.calls = []

    def create_repo(self, repo_id, **kwargs):
        self.calls.append(("create_repo", dict(kwargs, repo_id=repo_id)))

    def upload_folder(self, **kwargs):
        self.calls.append(("upload_folder", kwargs))
        return types.SimpleNamespace(oid=self.oid)


def _git_clean(*args):
    if args[:1] == ("rev-parse",):
        return "cafebabecafebabecafebabecafebabecafebabe\n"
    if args[:1] == ("status",):
        return ""
    raise AssertionError(f"commande git inattendue : {args}")


def _git_dirty(*args):
    if args[:1] == ("rev-parse",):
        return "cafebabecafebabecafebabecafebabecafebabe\n"
    if args[:1] == ("status",):
        return " M scripts/training/held_out.py\n"
    raise AssertionError(f"commande git inattendue : {args}")


class _Runner:
    def __init__(self, returncode=0):
        self.calls = []
        self.returncode = returncode

    def __call__(self, cmd, **kwargs):
        self.calls.append((cmd, kwargs))
        return types.SimpleNamespace(returncode=self.returncode)


def _run(argv, *, api=None, git=_git_clean, runner=None, env_file=None):
    api = _FakeApi() if api is None else api
    runner = _Runner() if runner is None else runner
    env_file = {"HF_TOKEN": TOKEN} if env_file is None else env_file
    code = launcher.main(
        argv, api=api, git_runner=git, runner=runner, env_file=env_file
    )
    return code, api, runner


def _command(runner):
    assert runner.calls, "aucune commande n'a ete lancee"
    return runner.calls[0][0]


def _env_of(command):
    """Les `--env K=V` de la commande, en dict."""
    out = {}
    for flag, value in zip(command, command[1:], strict=False):
        if flag == "--env":
            key, _, val = value.partition("=")
            out[key] = val
    return out


# --------------------------------------------------------------------------
# Une seule definition de l'empreinte, partagee avec le point d'entree.
# --------------------------------------------------------------------------


def test_the_launcher_and_the_entrypoint_share_one_digest_function():
    """Recopiee, la fonction divergerait -- et le garde approuverait deux
    mesures faites avec deux regles."""
    assert launcher.code_digest is ep.code_digest


# --------------------------------------------------------------------------
# Ce que le job recoit : l'empreinte REELLE de ce qui vient d'etre televerse.
# --------------------------------------------------------------------------


def test_it_sends_the_digest_of_the_local_training_directory():
    _, _, runner = _run(["--smoke"])
    assert _env_of(_command(runner))["OTAKU_CODE_DIGEST"] == ep.code_digest(
        TRAINING_DIR
    )


def test_it_pins_the_revision_the_upload_actually_created():
    """`snapshot_download` sans `revision` prend `main` : le job tournerait
    sur le code du PROCHAIN lancement. L'oid vient du televersement, pas
    d'une constante."""
    api = _FakeApi(oid="deadbeefdeadbeefdeadbeefdeadbeefdeadbeef")
    _, _, runner = _run(["--smoke"], api=api)
    env = _env_of(_command(runner))
    assert env["OTAKU_CODE_REVISION"] == "deadbeefdeadbeefdeadbeefdeadbeefdeadbeef"
    assert env["OTAKU_CODE_REVISION"] != "main"


def test_it_sends_the_head_sha_it_measured():
    _, _, runner = _run(["--smoke"])
    env = _env_of(_command(runner))
    assert env["OTAKU_CODE_GIT_SHA"] == "cafebabecafebabecafebabecafebabecafebabe"


def test_it_uploads_every_python_module_of_the_training_directory():
    _, api, _ = _run(["--smoke"])
    uploads = [kwargs for name, kwargs in api.calls if name == "upload_folder"]
    assert len(uploads) == 1
    upload = uploads[0]
    assert pathlib.Path(upload["folder_path"]).resolve() == TRAINING_DIR.resolve()
    assert upload["repo_type"] == "dataset"
    assert "*.py" in upload["allow_patterns"]


def test_it_prunes_modules_that_no_longer_exist_locally():
    """`upload_folder` n'efface rien de lui-meme : un module supprime en local
    survivrait dans le depot et serait telecharge par le job. Sans
    `delete_patterns`, l'empreinte refuserait le job A CHAQUE lancement
    suivant -- un garde qui bloque tout est un garde qu'on desactive."""
    _, api, _ = _run(["--smoke"])
    (upload,) = [kwargs for name, kwargs in api.calls if name == "upload_folder"]
    assert "*.py" in (upload.get("delete_patterns") or [])


# --------------------------------------------------------------------------
# Le SHA journalise doit etre honnete : pas de lancement sur un arbre sale.
# --------------------------------------------------------------------------


def test_it_refuses_to_launch_from_a_dirty_working_tree():
    """Sur un arbre sale, le SHA que le job affiche designe un commit dont le
    code n'est PAS celui qui tourne. L'empreinte resterait exacte, la
    provenance deviendrait un mensonge."""
    with pytest.raises(SystemExit) as excinfo:
        _run(["--smoke"], git=_git_dirty)
    assert "held_out.py" in str(excinfo.value)


def test_a_dirty_tree_uploads_nothing():
    api = _FakeApi()
    runner = _Runner()
    with pytest.raises(SystemExit):
        _run(["--smoke"], api=api, git=_git_dirty, runner=runner)
    assert api.calls == []
    assert runner.calls == []


def test_a_dirty_tree_can_be_launched_deliberately():
    """Le refus doit etre contournable EXPLICITEMENT, sinon il sera contourne
    en le supprimant."""
    _, _, runner = _run(["--smoke", "--allow-dirty"], git=_git_dirty)
    assert _env_of(_command(runner))["OTAKU_CODE_GIT_SHA"].endswith("-sale")


def test_the_dirty_check_looks_at_the_files_that_actually_travel():
    """Un `git status` global rendrait le garde inutilisable (ce depot a
    toujours du bruit ailleurs) ; il doit viser scripts/training et le point
    d'entree."""
    seen = []

    def git(*args):
        seen.append(args)
        return _git_clean(*args)

    _run(["--smoke"], git=git)
    status = [a for a in seen if a[:1] == ("status",)]
    assert status, "aucun `git status` n'a ete fait"
    paths = " ".join(status[0])
    assert "scripts/training" in paths
    assert "hf_job_entrypoint" in paths


# --------------------------------------------------------------------------
# Ce que le job ne doit PAS recevoir.
# --------------------------------------------------------------------------


def test_the_token_never_appears_in_the_command_line():
    """`--secrets HF_TOKEN` sans valeur : le CLI lit la variable dans SON
    environnement (`_get_extended_environ`), elle ne transite pas par argv --
    donc pas par les logs, l'historique du shell ni un `ps`."""
    _, _, runner = _run(["--smoke"])
    command, kwargs = runner.calls[0]
    assert TOKEN not in " ".join(command)
    assert "--secrets" in command
    assert command[command.index("--secrets") + 1] == "HF_TOKEN"
    assert kwargs["env"]["HF_TOKEN"] == TOKEN


def test_base_model_is_never_forwarded_to_the_job():
    """`train_otaku_qwen38.py` sort en SystemExit si BASE_MODEL est pose : il
    designe un AUTRE depot depuis que l'entrainement part du 4-bit. Un
    lanceur qui deverserait le .env dans le job tuerait le run au demarrage."""
    _, _, runner = _run(
        ["--smoke"],
        env_file={"HF_TOKEN": TOKEN, "BASE_MODEL": "Qwen/Qwen3.8-27B"},
    )
    command = _command(runner)
    assert "BASE_MODEL" not in " ".join(command)
    assert "BASE_MODEL" not in _env_of(command)


def test_only_declared_variables_reach_the_job():
    """Liste blanche, pas filtre : une variable inconnue du .env (cle Mapbox,
    mot de passe Postgres) n'a rien a faire dans un conteneur distant."""
    _, _, runner = _run(
        ["--smoke"],
        env_file={
            "HF_TOKEN": TOKEN,
            "MAPBOX_KEY": "pk.secret",
            "DB_PASSWORD": "hunter2",
        },
    )
    env = _env_of(_command(runner))
    assert set(env) <= set(launcher.JOB_ENV_KEYS)
    assert "pk.secret" not in " ".join(_command(runner))


def test_it_refuses_without_a_token():
    with pytest.raises(SystemExit) as excinfo:
        _run(["--smoke"], env_file={})
    assert "HF_TOKEN" in str(excinfo.value)


# --------------------------------------------------------------------------
# La forme de la commande : ce que `hf jobs uv run` en fera vraiment.
# --------------------------------------------------------------------------


def test_the_entrypoint_it_names_is_an_existing_file():
    """MESURE dans huggingface_hub 0.36.2 : `if is_url or not
    Path(script).is_file()` -- un chemin qui n'existe pas n'est PAS une
    erreur, il est traite comme une COMMANDE a executer dans le job. C'est le
    defaut de scripts/deploy/huggingface/launch_hf_job.py, qui nomme
    `scripts/deploy/hf_train_qwen35.py` (le fichier est sous
    `scripts/deploy/huggingface/`) : le job partirait et echouerait dans le
    conteneur, pas ici."""
    _, _, runner = _run(["--smoke"])
    command = _command(runner)
    assert pathlib.Path(command[-1]).is_file(), command[-1]
    assert pathlib.Path(command[-1]).name == "hf_job_entrypoint.py"


def test_the_script_comes_last_after_every_option():
    """`script_args` est declare `nargs="..."` : tout ce qui suit le script
    est avale comme argument du script, pas comme option du job."""
    _, _, runner = _run(["--smoke"])
    command = _command(runner)
    assert command[1:4] == ["jobs", "uv", "run"]
    assert command[-1].endswith("hf_job_entrypoint.py")


def test_smoke_and_real_runs_differ_where_it_costs_money():
    _, _, smoke_runner = _run(["--smoke"])
    _, _, real_runner = _run([])
    smoke, real = _command(smoke_runner), _command(real_runner)

    assert _env_of(smoke)["SMOKE"] == "1"
    assert "SMOKE" not in _env_of(real)

    smoke_timeout = smoke[smoke.index("--timeout") + 1]
    real_timeout = real[real.index("--timeout") + 1]
    assert smoke_timeout != real_timeout
    assert launcher._hours(smoke_timeout) < launcher._hours(real_timeout)


def test_the_flavor_is_explicit_and_overridable():
    _, _, runner = _run(["--smoke", "--flavor", "a10g-large"])
    command = _command(runner)
    assert command[command.index("--flavor") + 1] == "a10g-large"


def test_dry_run_uploads_nothing_and_launches_nothing():
    """Le geste qui coute de l'argent doit avoir une repetition gratuite."""
    api = _FakeApi()
    runner = _Runner()
    code = launcher.main(
        ["--smoke", "--dry-run"],
        api=api,
        git_runner=_git_clean,
        runner=runner,
        env_file={"HF_TOKEN": TOKEN},
    )
    assert code == 0
    assert api.calls == []
    assert runner.calls == []


def test_a_failed_submission_is_not_reported_as_a_success():
    _, _, _ = _run(["--smoke"])  # sanite
    code, _, _ = _run(["--smoke"], runner=_Runner(returncode=3))
    assert code == 3


# --------------------------------------------------------------------------
# Le fichier .env : une seule lecture, partagee.
# --------------------------------------------------------------------------


def test_the_dotenv_reader_is_shared_with_the_existing_launcher():
    from scripts.deploy.huggingface import env_file as shared, launch_hf_job

    assert launcher.load_env_file is shared.load_env_file
    assert launch_hf_job.load_env_file is shared.load_env_file


def test_the_dotenv_reader_keeps_the_behaviour_it_replaces(tmp_path):
    path = tmp_path / ".env"
    path.write_text(
        "# commentaire\nHF_TOKEN=\"hf_abc\"\nEMPTY=\nQUOTED='val'\nNOEQ\n",
        encoding="utf-8",
    )
    from scripts.deploy.huggingface import env_file as shared

    values = shared.load_env_file(path)
    assert values["HF_TOKEN"] == "hf_abc"
    assert values["QUOTED"] == "val"
    assert values["EMPTY"] == ""
    assert "NOEQ" not in values


# --- La repetition de checkpoint -------------------------------------------
#
# `--smoke` ne pousse rien : `push_to_hub=not SMOKE`. Le chemin de sauvegarde
# vers le Hub -- `_push_from_checkpoint`, `hub_strategy="checkpoint"`,
# `hub_always_push=True` -- n'a donc JAMAIS tourne, ni en fumee ni sur le run
# reel mort a 7 h 18 avant le pas 250. `--rehearse-checkpoint` l'exerce avec
# des periodes courtes.


def test_the_rehearsal_reaches_the_job_as_its_own_variable():
    _, _, runner = _run(["--rehearse-checkpoint"])
    env = _env_of(_command(runner))
    assert env["REHEARSE_CHECKPOINT"] == "1"
    assert "SMOKE" not in env, (
        "la repetition partirait en mode fumee : elle ne publierait rien, "
        "donc elle n'exercerait rien."
    )


def test_the_two_rehearsal_modes_cannot_be_asked_for_together():
    """`--smoke` desactive la publication, `--rehearse-checkpoint` en depend.
    Les demander ensemble n'a pas de sens, et le silence donnerait un job qui
    tourne pour rien."""
    with pytest.raises(SystemExit):
        launcher.parse_args(["--smoke", "--rehearse-checkpoint"])


def test_the_rehearsal_is_billed_like_a_short_run_not_like_a_real_one():
    _, _, rehearsal = _run(["--rehearse-checkpoint"])
    _, _, real = _run([])
    rehearsal_timeout = _command(rehearsal)[_command(rehearsal).index("--timeout") + 1]
    real_timeout = _command(real)[_command(real).index("--timeout") + 1]
    assert launcher._hours(rehearsal_timeout) < launcher._hours(real_timeout)


def test_the_rehearsal_help_says_why_it_exists():
    """Une option dont l'aide ne dit que ce qu'elle FAIT sera lue comme
    facultative. Celle-ci existe parce que le mecanisme dont depend la survie
    d'un run de 35 h n'a JAMAIS tourne une seule fois."""
    import contextlib
    import io

    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):
        with pytest.raises(SystemExit):
            launcher.parse_args(["--help"])
    text = buffer.getvalue().lower()

    assert "--rehearse-checkpoint" in text
    assert "jamais" in text, (
        "l'aide ne dit pas POURQUOI ce mode existe : le chemin de sauvegarde "
        "vers le Hub n'a jamais ete exerce, ni en fumee ni sur le run reel."
    )
