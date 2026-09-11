"""Logique pure de la sonde (verdicts, rapport, chemin nichés) — aucun réseau."""

from scripts.probe.labs_e2e import Result, verdict_for, write_report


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


def test_report_is_a_markdown_table_with_environment(tmp_path):
    results = [Result("tot", "B", "OK", 200, 1.2, -5, 4100, "")]
    out = tmp_path / "r.md"
    write_report(
        results, {"gpu": "RTX 4060", "LLM_MODEL_NAME": "qwen2.5:7b-instruct"}, out
    )
    text = out.read_text(encoding="utf-8")
    assert "| tot | B | OK |" in text and "qwen2.5:7b-instruct" in text
