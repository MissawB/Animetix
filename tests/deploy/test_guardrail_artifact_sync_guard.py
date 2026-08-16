"""``sync_web_assets_to_gcs.sh`` is the only path the guardrail CPU artifact has.

``data/artifacts/prompt_guard_char_ngram.joblib`` is gitignored
(``.gitignore``: ``data/artifacts/*.joblib``), so **no clone has it**. That makes
the sync script the single delivery channel -- and it makes two failure modes
live at once:

1. ``gsutil -m rsync -r -d data/artifacts`` carries ``-d``, which deletes remote
   objects absent from the source. Running the pre-deploy step from a fresh
   clone therefore **deletes the artifact from the bucket**. The next deploy is
   green, the stage degrades open (design 7.2), and the guardrail does nothing.
2. The shadow-mode reminder it prints -- the mandatory first-deploy condition of
   design 4.5 ter -- drifted out of step with the rest of the repo. The
   2026-08-09 migration (``0061_aisafetyevent_shadow``) replaced a free-text
   probe with a real column; ``settings.py`` and ``docs/DEPLOY_LFS_TO_GCS.md``
   were updated and this script was missed. It is the copy the operator runs,
   so the stale wording is the one that gets followed.

These tests run the real script against a throwaway repo tree with ``gsutil``
stubbed out, so they assert what the operator actually gets, not that the source
text contains a reassuring string. Asserting a guard *exists* would pass even if
the guard never fired -- the vacuous-assertion trap the prefilter design calls
out by name (section 8).
"""

import os
import pathlib
import shutil
import stat
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "deploy" / "gcp" / "sync_web_assets_to_gcs.sh"
ARTIFACT = "prompt_guard_char_ngram.joblib"

BASH = shutil.which("bash")
pytestmark = pytest.mark.skipif(BASH is None, reason="needs bash to run the script")


def _fake_repo(tmp_path: pathlib.Path, *, with_artifact: bool) -> pathlib.Path:
    """A minimal tree carrying everything the script touches before it uploads."""
    root = tmp_path / "repo"
    (root / "scripts" / "deploy" / "gcp").mkdir(parents=True)
    (root / "data" / "processed").mkdir(parents=True)
    (root / "data" / "artifacts").mkdir(parents=True)
    (root / "frontend" / "public").mkdir(parents=True)

    shutil.copy(SCRIPT, root / "scripts" / "deploy" / "gcp" / SCRIPT.name)

    # Real bytes, not LFS pointers -- otherwise the script's existing
    # guard_hydrated fires first and we would be testing the wrong refusal.
    (root / "data" / "processed" / "combat_data.json").write_text(
        "{}", encoding="utf-8"
    )
    (root / "frontend" / "public" / "favicon-32x32.png").write_bytes(
        b"\x89PNG\r\n\x1a\n"
    )
    if with_artifact:
        (root / "data" / "artifacts" / ARTIFACT).write_bytes(b"not-really-a-pickle")
    return root


def _stub_gsutil(tmp_path: pathlib.Path) -> pathlib.Path:
    """A ``gsutil`` that succeeds silently, so no test can reach the network."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    stub = bin_dir / "gsutil"
    stub.write_text('#!/bin/sh\necho "gsutil $*"\nexit 0\n', encoding="utf-8")
    stub.chmod(stub.stat().st_mode | stat.S_IEXEC | stat.S_IXGRP | stat.S_IXOTH)
    return bin_dir


def _run(tmp_path: pathlib.Path, *, with_artifact: bool) -> subprocess.CompletedProcess:
    root = _fake_repo(tmp_path, with_artifact=with_artifact)
    bin_dir = _stub_gsutil(tmp_path)
    env = dict(os.environ, PATH=f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    return subprocess.run(
        [BASH, str(root / "scripts" / "deploy" / "gcp" / SCRIPT.name)],
        capture_output=True,
        text=True,
        env=env,
        timeout=120,
    )


def test_a_missing_artifact_stops_the_sync_before_rsync_can_delete_it(tmp_path):
    result = _run(tmp_path, with_artifact=False)

    assert result.returncode != 0, (
        "The sync ran to completion without the guardrail artifact on disk. "
        "`rsync -d` mirrors deletions, so this run would have REMOVED "
        f"{ARTIFACT} from gs://animetix-deploy-assets, and the next deploy "
        "would ship a web image whose CPU prefilter degrades open -- green "
        f"pipeline, dead control.\nstdout:\n{result.stdout}\nstderr:\n{result.stderr}"
    )
    combined = result.stdout + result.stderr
    assert ARTIFACT in combined, (
        "The script refused but never named the missing artifact, so the "
        f"operator cannot tell what to do next.\n{combined}"
    )


def test_the_artifacts_rsync_never_runs_when_the_artifact_is_missing(tmp_path):
    result = _run(tmp_path, with_artifact=False)

    # The stub echoes every invocation, so this reads the real call sequence.
    assert "rsync -r -d data/artifacts" not in result.stdout, (
        "The destructive mirror of data/artifacts was invoked despite the "
        f"artifact being absent.\n{result.stdout}"
    )


def test_a_deliberate_bypass_still_says_the_guardrail_will_be_inert(tmp_path):
    """The escape hatch must not be a quiet one.

    Refusing outright would strand an ordinary catalogue refresh whenever the
    gitignored artifact is absent -- which is its normal state in a fresh clone.
    So a bypass has to exist. But a bypass that prints nothing recreates the
    exact mode this guard is here to stop: a green sync, a green deploy, and a
    prefilter that silently does nothing.
    """
    root = _fake_repo(tmp_path, with_artifact=False)
    bin_dir = _stub_gsutil(tmp_path)
    env = dict(
        os.environ,
        PATH=f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
        ALLOW_MISSING_GUARDRAIL_ARTIFACT="1",
    )
    result = subprocess.run(
        [BASH, str(root / "scripts" / "deploy" / "gcp" / SCRIPT.name)],
        capture_output=True,
        text=True,
        env=env,
        timeout=120,
    )
    combined = result.stdout + result.stderr

    assert (
        result.returncode == 0
    ), f"The documented bypass did not let the sync through.\n{combined}"
    assert ARTIFACT in combined, (
        "The bypass ran silently. The operator just mirrored a bucket without "
        "the guardrail model and got no hint that the CPU prefilter will ship "
        f"inert.\n{combined}"
    )


def test_the_shadow_command_sets_the_sample_rate_too(tmp_path):
    """``DEPLOY_LFS_TO_GCS.md`` calls this "la formulation unique"; it must hold here.

    ``GUARDRAIL_CPU_SHADOW_SAMPLE_RATE`` defaults to 1.0, but a mandatory
    instruction cannot lean on a default an earlier run may have changed.
    """
    result = _run(tmp_path, with_artifact=True)
    combined = result.stdout + result.stderr

    assert "GUARDRAIL_CPU_SHADOW_SAMPLE_RATE=1.0" in combined, (
        "The printed shadow command omits the sample rate, so an operator who "
        "copies it inherits whatever rate a previous deploy left behind.\n"
        f"{combined}"
    )


def test_the_reminder_reads_shadow_samples_by_column_not_by_free_text(tmp_path):
    """The 2026-08-09 fix replaced a substring probe with a real column.

    ``settings.py`` and ``docs/DEPLOY_LFS_TO_GCS.md`` were updated; this script
    was missed and still taught ``reasoning contains 'mode=shadow'``. It is the
    copy the operator actually executes, so the stale one is the one that gets
    used -- and it breaks silently the first time the reasoning string is
    reformatted, taking the only pre-arming false-positive check with it.
    """
    result = _run(tmp_path, with_artifact=True)
    combined = result.stdout + result.stderr

    assert "shadow=True" in combined, (
        "The reminder does not point at AISafetyEvent.objects.filter(shadow=True).\n"
        f"{combined}"
    )
    assert "reasoning" not in combined, (
        "The reminder still routes the operator through the free-text "
        f"`reasoning` field that migration 0061 exists to replace.\n{combined}"
    )


def test_a_healthy_sync_still_completes(tmp_path):
    """The guard must not turn an ordinary asset refresh into a failure."""
    result = _run(tmp_path, with_artifact=True)

    assert result.returncode == 0, (
        f"A complete tree failed to sync.\nstdout:\n{result.stdout}\n"
        f"stderr:\n{result.stderr}"
    )
    assert (
        "rsync -r -d data/artifacts" in result.stdout
    ), f"data/artifacts was never mirrored on the healthy path.\n{result.stdout}"
