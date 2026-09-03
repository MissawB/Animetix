"""La repetition de checkpoint : ce qu'elle mesure, et ce qu'elle en dit.

POURQUOI CE MODE EXISTE.
Au 2026-09-03, apres deux runs payes, `_push_from_checkpoint`,
`hub_strategy="checkpoint"` et `hub_always_push=True` n'avaient JAMAIS ete
executes. La fumee ne pousse rien (`push_to_hub=not SMOKE`) et fait cinq pas ;
le run reel est mort a 7 h 18, avant le pas 250. Les trois decisions dont
depend la survie d'un run de 35 h etaient lues dans la source de
`transformers` et jamais vues a l'oeuvre.

Une repetition n'atteint pas les regimes periodiques en durant plus
longtemps : elle les atteint en RACCOURCISSANT LES PERIODES.

CE QUE CE FICHIER GARDE.
Le module ne se contente pas de declencher des poussees : il RAPPORTE. Un
instrument dont le rapport ne discrimine pas est un instrument qui ne mesure
rien -- on aurait paye la repetition pour lire « ok ». Chaque test ci-dessous
verifie que le rapport DIT quelque chose de faux quand la chose mesuree est
fausse, et surtout dans les trois cas ou un garde naif serait vert : aucune
sauvegarde observee, aucun checkpoint arrive, poussee plus longue que la
periode.
"""

import pathlib
import sys

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "scripts" / "training"))

import checkpoint_rehearsal as cr  # noqa: E402

# --- Le drapeau -----------------------------------------------------------


def test_the_mode_is_off_unless_explicitly_asked_for():
    """Il PUBLIE dans la quarantaine : il ne doit jamais s'allumer tout seul."""
    for environ in ({}, {"REHEARSE_CHECKPOINT": ""}, {"REHEARSE_CHECKPOINT": "0"}):
        assert cr.rehearsing(environ) is False, environ


def test_the_mode_turns_on_for_the_usual_spellings():
    for value in ("1", "true", "TRUE", "yes", " 1 "):
        assert cr.rehearsing({"REHEARSE_CHECKPOINT": value}) is True, value


# --- La taille d'un checkpoint, qui n'a jamais ete mesuree ----------------


def test_it_measures_a_checkpoint_directory_recursively(tmp_path):
    """Un checkpoint est un DOSSIER : adaptateur, optimizer.pt, scheduler.pt,
    etat des RNG. Ne compter que le premier niveau sous-estimerait ce qui
    voyage vers le Hub -- c'est-a-dire la duree de la poussee."""
    root = tmp_path / "checkpoint-1"
    (root / "sub").mkdir(parents=True)
    (root / "adapter_model.safetensors").write_bytes(b"x" * 1000)
    (root / "sub" / "optimizer.pt").write_bytes(b"y" * 2000)
    assert cr.directory_size_bytes(root) == 3000


def test_a_missing_checkpoint_directory_measures_zero_rather_than_raising():
    """La repetition ne doit pas mourir en mesurant : son but est de
    RAPPORTER, y compris que le checkpoint attendu n'est pas la."""
    assert cr.directory_size_bytes(pathlib.Path("nexiste-pas")) == 0


# --- `last-checkpoint` : reecrit, ou accumule ? ---------------------------


def test_a_rewritten_last_checkpoint_is_recognised():
    files = [
        "README.md",
        "held_out.jsonl",
        "last-checkpoint/adapter_model.safetensors",
        "last-checkpoint/optimizer.pt",
    ]
    verdict = cr.classify_repo_files(files)
    assert verdict["has_last_checkpoint"] is True
    assert verdict["accumulated"] == []


def test_accumulated_checkpoint_directories_are_named_not_just_counted():
    """Si `hub_strategy` se mettait a accumuler, le depot de quarantaine
    grossirait a chaque sauvegarde -- 25 fois par epoque a `save_steps=50`.
    Le rapport doit NOMMER les dossiers, pas se contenter d'un booleen."""
    files = [
        "last-checkpoint/adapter_model.safetensors",
        "checkpoint-1/adapter_model.safetensors",
        "checkpoint-2/adapter_model.safetensors",
    ]
    verdict = cr.classify_repo_files(files)
    assert verdict["accumulated"] == ["checkpoint-1", "checkpoint-2"]


def test_a_repo_without_any_checkpoint_is_a_failure_not_a_success():
    """Le cas le plus important, et celui qu'un garde naif rendrait vert : la
    poussee n'a pas eu lieu du tout. C'est exactement ce qui s'est passe le
    2026-09-03 -- trois fichiers, 0,6 Mo, aucun checkpoint."""
    verdict = cr.classify_repo_files(["README.md", "held_out.jsonl"])
    assert verdict["has_last_checkpoint"] is False


# --- Le rapport, qui doit discriminer ------------------------------------

OK_FILES = ["last-checkpoint/adapter_model.safetensors"]


def _records(*seconds):
    return [
        {"step": index + 1, "seconds": value, "bytes": 120 * 1024 * 1024}
        for index, value in enumerate(seconds)
    ]


def _report(records, repo_files=None):
    return cr.format_rehearsal_report(
        records=records,
        repo_files=OK_FILES if repo_files is None else repo_files,
        quarantine_repo="MissawB/fake-quarantine",
        real_save_steps=50,
    )


def test_the_report_says_the_push_fits_inside_the_real_save_period():
    assert "VERDICT : la poussee tient" in _report(_records(30.0, 28.0))


def test_the_report_refuses_when_a_push_outlasts_the_real_save_period():
    """Le point qui n'a jamais ete mesure : si une poussee dure plus longtemps
    que la periode de sauvegarde, `hub_always_push=True` SERIALISE le run --
    et le seul symptome serait un debit qui derive, sans un mot dans le log."""
    too_long = 50 * cr.MEASURED_SECONDS_PER_STEP + 1
    report = _report(_records(12.0, too_long))
    assert "VERDICT : la poussee NE TIENT PAS" in report
    assert "serialise" in report


def test_the_report_refuses_when_nothing_was_pushed_at_all():
    report = _report(_records(30.0, 28.0), repo_files=["README.md"])
    assert "AUCUN checkpoint" in report
    assert "VERDICT : la poussee tient" not in report


def test_the_report_names_accumulated_directories_when_there_are_any():
    report = _report(
        _records(30.0, 28.0),
        repo_files=OK_FILES + ["checkpoint-1/adapter_model.safetensors"],
    )
    assert "checkpoint-1" in report
    assert "accumul" in report.lower()


def test_the_report_says_no_save_was_observed_when_there_are_no_records():
    """Anti-vacuite : zero sauvegarde ne doit pas se lire comme zero
    probleme. C'est la forme la plus dangereuse d'un instrument casse."""
    report = _report([])
    assert "AUCUNE sauvegarde" in report
    assert "VERDICT : la poussee tient" not in report


def test_the_report_warns_that_it_left_artefacts_behind():
    """« Dis-le dans le message final, pour que personne ne prenne ces
    checkpoints pour ceux d'un vrai entrainement. »"""
    report = _report(_records(30.0))
    assert "MissawB/fake-quarantine" in report
    assert "REPETITION" in report
    assert "entrainement" in report


def test_the_report_carries_the_checkpoint_size_that_was_never_measured():
    assert "120.0 Mio" in _report(_records(30.0))


def test_the_report_states_the_period_it_judged_against():
    """Le verdict n'a de sens que rapporte a une periode. Sans elle, « la
    poussee tient » ne se re-verifie pas quand `save_steps` bouge."""
    report = _report(_records(30.0))
    assert "50" in report and str(cr.MEASURED_SECONDS_PER_STEP) in report


# --- La sonde elle-meme ---------------------------------------------------


def test_the_probe_records_one_entry_per_save_with_a_duration(tmp_path):
    """La sonde mesure l'ecart entre la fin du pas et la fin de la
    sauvegarde : c'est la que vivent l'ecriture, la poussee, et l'attente
    bloquante de la poussee precedente."""
    (tmp_path / "checkpoint-1").mkdir()
    (tmp_path / "checkpoint-1" / "adapter_model.safetensors").write_bytes(b"z" * 512)

    clock = iter([100.0, 130.0])
    records = []
    probe = cr.build_probe(tmp_path, records, clock=lambda: next(clock))
    state = type("S", (), {"global_step": 1})()

    probe.on_step_end(None, state, None)
    probe.on_save(None, state, None)

    assert records == [{"step": 1, "seconds": 30.0, "bytes": 512}]


def test_the_probe_is_a_real_trainer_callback():
    """Sinon `trainer.add_callback` l'accepterait sans jamais l'appeler, et la
    repetition rendrait un rapport vide -- un instrument silencieux qui a
    l'air de marcher."""
    from transformers import TrainerCallback

    probe = cr.build_probe(pathlib.Path("."), [])
    assert isinstance(probe, TrainerCallback)
