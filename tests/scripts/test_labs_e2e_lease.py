"""La sonde laisse le bail VRAM orchestrer, et joint son journal au rapport.

Avant le bail, la sonde déchargeait Ollama entre les groupes B et C et
appelait `release-models/` après chaque ligne C : sur 8 Go, deux capacités ne
cohabitaient pas. Le bail (`GpuBudget`) évince maintenant lui-même ; la sonde
ne décharge plus rien par défaut (`--release` reste disponible pour comparer)
et lit `labs/admin/gpu-budget/` à la fin pour écrire ce que le bail a fait.
"""

import scripts.probe.labs_e2e as labs_e2e
from scripts.probe.labs_e2e import Probe, Result, run, write_report


class FakeResponse:
    status_code = 200
    content = b'{"ok": true}'
    ok = True

    def json(self):
        return {"ok": True}


class FakeSession:
    def request(self, method, url, **kwargs):
        return FakeResponse()


def _quiet(monkeypatch):
    monkeypatch.setattr(labs_e2e, "_balance", lambda base, s: 100)
    monkeypatch.setattr(labs_e2e, "_vram_used_mb", lambda: None)


PROBES = [
    Probe("tot", "B", "labs/tot/", "POST", lambda fx: ({}, {}), "ok"),
    Probe("flux", "C", "labs/flux/", "POST", lambda fx: ({}, {}), "ok"),
]


def test_run_no_longer_unloads_ollama_between_b_and_c(monkeypatch):
    """La fonction a disparu avec son seul appel : rien à monkeypatcher, on
    vérifie son absence, et qu'un B suivi d'un C traverse `run()` sans elle.
    Un ancien appelant qui passerait encore `ollama_model=` doit être refusé."""
    import pytest

    _quiet(monkeypatch)
    assert not hasattr(labs_e2e, "_unload_ollama")
    results = run("http://x", FakeSession(), PROBES, {})
    assert [r.verdict for r in results] == ["OK", "OK"]
    with pytest.raises(TypeError):
        run("http://x", FakeSession(), PROBES, {}, ollama_model="qwen")


def test_run_does_not_release_by_default(monkeypatch):
    _quiet(monkeypatch)
    calls = []
    monkeypatch.setattr(labs_e2e, "_release", lambda base, s: calls.append(base))
    run("http://x", FakeSession(), PROBES, {})
    assert calls == []


def test_run_releases_after_each_c_row_when_asked(monkeypatch):
    _quiet(monkeypatch)
    calls = []
    monkeypatch.setattr(labs_e2e, "_release", lambda base, s: calls.append(base))
    run("http://x", FakeSession(), PROBES, {}, release=True)
    assert calls == ["http://x"]  # une seule ligne C dans PROBES


# --- lecture du journal, best-effort comme `_release` -----------------------


class _Session:
    def __init__(self, response=None, error=None):
        self._response, self._error, self.urls = response, error, []

    def get(self, url, timeout=None):
        self.urls.append(url)
        if self._error:
            raise self._error
        return self._response


class _Resp:
    def __init__(self, ok, payload=None, status_code=200):
        self.ok, self._payload, self.status_code = ok, payload, status_code

    def json(self):
        return self._payload


def test_gpu_budget_is_read_from_the_admin_endpoint():
    payload = {"residents": ["flux"], "journal": [], "vram_free_mb": 5000}
    s = _Session(response=_Resp(True, payload))
    assert labs_e2e._gpu_budget("http://x", s) == payload
    assert s.urls == ["http://x/api/v1/labs/admin/gpu-budget/"]


def test_gpu_budget_is_none_on_http_error_or_exception():
    assert (
        labs_e2e._gpu_budget("http://x", _Session(response=_Resp(False, 503))) is None
    )
    assert labs_e2e._gpu_budget("http://x", _Session(error=ConnectionError())) is None


# --- section « Journal du bail » du rapport ---------------------------------

RESULTS = [Result("flux", "C", "OK", 200, 12.0, -20, 7000, "")]


def _report(tmp_path, **kwargs):
    out = tmp_path / "r.md"
    write_report(RESULTS, {"gpu": "RTX 4060"}, out, **kwargs)
    return out.read_text(encoding="utf-8")


def test_report_writes_the_lease_journal_as_a_table(tmp_path):
    import datetime

    t = 1_757_700_000.0
    heure = datetime.datetime.fromtimestamp(t).strftime("%H:%M:%S")
    text = _report(
        tmp_path,
        gpu_budget={
            "residents": ["llm", "flux"],
            "journal": [
                {"t": t, "event": "evict", "capability": "xtts", "free_mb": 6900},
                {"t": t + 1, "event": "load", "capability": "flux", "free_mb": 300},
            ],
            "vram_free_mb": 300,
        },
    )
    assert "## Journal du bail" in text
    assert "| heure | événement | capacité | VRAM libre (Mo) |" in text
    assert f"| {heure} | evict | xtts | 6900 |" in text
    assert "| load | flux | 300 |" in text
    assert "Résidents à la fin : llm, flux" in text
    # Le tableau des résultats reste intact devant la nouvelle section.
    assert text.index("| flux | C | OK |") < text.index("## Journal du bail")


def test_report_says_unavailable_when_the_endpoint_could_not_be_read(tmp_path):
    text = _report(tmp_path, gpu_budget=None)
    assert "Journal du bail : indisponible (endpoint absent ou erreur)" in text
    assert "| heure |" not in text


def test_report_says_empty_when_the_lease_is_a_noop(tmp_path):
    text = _report(tmp_path, gpu_budget={"residents": [], "journal": []})
    assert "Journal du bail : vide (bail no-op, pas de CUDA)" in text
    assert "| heure |" not in text


def test_report_without_gpu_budget_argument_still_works(tmp_path):
    """Les appelants existants (`test_labs_e2e_report.py`) ne passent rien."""
    out = tmp_path / "r.md"
    write_report(RESULTS, {"gpu": "RTX 4060"}, out)
    assert "| flux | C | OK |" in out.read_text(encoding="utf-8")


# --- CLI : `--release` remplace `--no-release`, défaut désactivé -------------


def test_cli_release_flag_is_off_by_default_and_no_release_is_gone(monkeypatch):
    """On lit la table d'arguments sans lancer la sonde : le parser est
    construit dans `main`, on intercepte donc `parse_args` pour le capturer
    et on sort avant tout accès à Django ou au réseau."""
    import argparse

    captured = {}

    def fake_parse_args(self, argv=None, namespace=None):
        captured["parser"] = self
        raise SystemExit(0)  # on ne veut que le parser

    monkeypatch.setattr(argparse.ArgumentParser, "parse_args", fake_parse_args)
    try:
        labs_e2e.main([])
    except SystemExit:
        pass
    parser = captured["parser"]
    flags = {a.dest: a for a in parser._actions}
    assert "release" in flags and flags["release"].default is False
    assert "--release" in flags["release"].option_strings
    assert "no_release" not in flags
