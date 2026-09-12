"""Logique pure de la sonde (verdicts, rapport, chemin nichés) — aucun réseau."""

import scripts.probe.labs_e2e as labs_e2e
from scripts.probe.labs_e2e import Probe, Result, run, verdict_for, write_report


def test_a_200_with_the_field_the_page_reads_is_ok():
    assert verdict_for(200, {"audio_data": "..."}, "audio_data")[0] == "OK"


def test_a_200_without_that_field_is_broken_not_ok():
    verdict, detail = verdict_for(200, {"audio_url": "..."}, "audio_data")
    assert verdict == "BROKEN" and "audio_data" in detail


def test_a_503_with_a_readable_message_is_honest():
    assert (
        verdict_for(503, {"error": "x", "message": "Le brain dort"}, "image")[0]
        == "UNAVAILABLE"
    )


def test_a_503_without_message_is_broken():
    assert verdict_for(503, {"error": "svc_unavailable"}, "image")[0] == "BROKEN"


def test_a_list_response_is_checked_by_index():
    assert verdict_for(200, [{"id": 1}], "0")[0] == "OK"


def test_a_dotted_expected_field_is_resolved_through_nested_dicts():
    body = {"phases": {"prepare": {"proposal_id": "p-1"}}}
    assert verdict_for(200, body, "phases.prepare.proposal_id")[0] == "OK"
    verdict, detail = verdict_for(
        200, {"phases": {"prepare": {}}}, "phases.prepare.proposal_id"
    )
    assert verdict == "BROKEN" and "phases.prepare.proposal_id" in detail


def test_a_202_with_the_field_the_page_reads_is_ok():
    """`MangaVoiceLabView` rend 202 `{"status": "accepted", "task_id": ...}` --
    un workflow GCP asynchrone accepte, pas un echec."""
    assert (
        verdict_for(202, {"status": "accepted", "task_id": "t1"}, "task_id")[0] == "OK"
    )


def test_a_202_without_the_field_is_still_broken():
    assert verdict_for(202, {"status": "accepted"}, "task_id")[0] == "BROKEN"


def test_run_survives_balance_raising(monkeypatch):
    """Une panne (ConnectionError/Timeout) dans `_balance` pendant une ligne C
    est réaliste (serveur pas encore prêt ou tombé en cours de route) : elle
    ne doit pas remonter hors de `run()` et faire perdre les résultats déjà
    mesurés -- la ligne en cours devient BROKEN, `bx_delta` reste `None`, et
    la boucle continue."""

    def _raise(base, s):
        raise ConnectionError("boom")

    monkeypatch.setattr(labs_e2e, "_balance", _raise)
    monkeypatch.setattr(labs_e2e, "_vram_used_mb", lambda: None)

    class FakeResponse:
        status_code = 200
        content = b'{"ok": true}'

        def json(self):
            return {"ok": True}

    class FakeSession:
        def request(self, method, url, **kwargs):
            raise AssertionError("ne doit pas etre appele : _balance casse avant")

    probe = Probe("crashy", "C", "labs/x/", "POST", lambda fx: ({}, {}), "ok")
    results = run("http://x", FakeSession(), [probe], {})

    assert len(results) == 1
    assert results[0].verdict == "BROKEN"
    assert results[0].bx_delta is None
    assert "boom" in results[0].detail


def test_report_is_a_markdown_table_with_environment(tmp_path):
    results = [Result("tot", "B", "OK", 200, 1.2, -5, 4100, "")]
    out = tmp_path / "r.md"
    write_report(
        results, {"gpu": "RTX 4060", "LLM_MODEL_NAME": "qwen2.5:7b-instruct"}, out
    )
    text = out.read_text(encoding="utf-8")
    assert "| tot | B | OK |" in text and "qwen2.5:7b-instruct" in text
