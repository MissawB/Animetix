"""Lockstep guard for the ruff/black/mypy toolchain.

Audit dette 2026-08-06: the pre-push `mypy` hook launched mypy from `.venv`,
the one environment where it *cannot* start (it needs `pathspec>=1.0` while the
project locks pin 0.12.1). The hook called itself "miroir CI" and verified
nothing. Same failure class as the coverage gate — a local guard silently
weaker than the CI one — so it gets the same kind of guard.

Two invariants:
  1. the pre-push mypy hook must NOT run out of the project `.venv`;
  2. the three tool versions must be identical in ci.yml and in the
     docs/COMMANDS.md setup line that developers copy-paste, since nothing
     else keeps them aligned (Dependabot cannot see a `pip install` inside a
     `run:` step, so both are hand-maintained).
"""

import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]

_TOOLS = ("ruff", "black", "mypy")


def _read(rel: str) -> str:
    return (REPO / rel).read_text(encoding="utf-8")


def _pins(text: str) -> dict[str, str]:
    """Every `tool==version` pin found in a file, keyed by tool."""
    return {
        tool: version
        for tool, version in re.findall(r"\b(ruff|black|mypy)==([\w.]+)", text)
    }


def test_pre_push_mypy_hook_does_not_run_from_the_project_venv():
    config = _read(".pre-commit-config.yaml")
    entry = next(
        (line for line in config.splitlines() if "-m mypy" in line),
        None,
    )
    assert entry, "the pre-push mypy hook lost its entry — update this guard"
    assert "--venv .venv-tools" in entry, (
        "the pre-push mypy hook must run from .venv-tools: mypy cannot start "
        "inside the project .venv (pathspec>=1.0 vs the 0.12.1 pinned by the "
        f"locks). Offending entry: {entry.strip()}"
    )


def test_lint_tool_versions_are_in_lockstep_between_ci_and_docs():
    ci = _pins(_read(".github/workflows/ci.yml"))
    docs = _pins(_read("docs/COMMANDS.md"))
    for tool in _TOOLS:
        assert tool in ci, f"ci.yml no longer pins {tool} — update this guard"
        assert tool in docs, (
            f"docs/COMMANDS.md no longer pins {tool}; developers would build a "
            ".venv-tools that disagrees with CI"
        )
    assert ci == docs, f"lint toolchain versions diverge: ci={ci} docs={docs}"


def test_precommit_hook_revisions_match_the_ci_pins():
    ci = _pins(_read(".github/workflows/ci.yml"))
    config = _read(".pre-commit-config.yaml")
    found = re.findall(
        r"github\.com/(astral-sh/ruff-pre-commit|psf/black)\s*\n\s*rev:\s*v?([\w.]+)",
        config,
    )
    revs = {"ruff" if "ruff" in repo else "black": rev for repo, rev in found}
    for tool in ("ruff", "black"):
        assert tool in revs, f"the {tool} pre-commit hook disappeared"
        assert revs[tool] == ci[tool], (
            f"{tool} differs between the pre-commit hook ({revs[tool]}) and "
            f"ci.yml ({ci[tool]}): a commit could pass locally and fail CI"
        )
