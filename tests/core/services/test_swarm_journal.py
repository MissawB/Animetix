import json


def _trace_and_fp():
    from core.domain.services.swarm.debate import (
        AgentVote,
        DebateTrace,
        extract_fingerprint,
    )

    trace = DebateTrace(
        fact="Luffy possède le Gomu Gomu no Mi.",
        media="One Piece",
        # revised=True : cet agent a réellement répondu au tour 2 (et tenu),
        # sinon il ne serait plus compté comme dissident (cf. spec §5).
        votes=(AgentVote("Expert Lore", 0.2, 0.2, 0.9, True),),
        consensus_score=0.74,
        threshold=0.70,
        accepted=True,
    )
    return trace, extract_fingerprint(trace)


def test_une_ligne_jsonl_par_examen(tmp_path):
    from core.domain.services.swarm.journal import SentinelJournal

    path = tmp_path / "sub" / "sentinel.jsonl"
    journal = SentinelJournal(str(path))
    trace, fp = _trace_and_fp()

    journal.record(trace, fp, flipped=True, mode="active")
    journal.record(trace, fp, flipped=False, mode="active")

    lines = path.read_text(encoding="utf-8").strip().split("\n")
    assert len(lines) == 2
    first = json.loads(lines[0])
    assert first["flipped"] is True
    assert first["mode"] == "active"
    assert first["media"] == "One Piece"
    assert first["fingerprint"]["top_dissent_relevance"] == 0.9


def test_le_fait_est_hache_pas_recopie(tmp_path):
    from core.domain.services.swarm.journal import SentinelJournal

    path = tmp_path / "sentinel.jsonl"
    trace, fp = _trace_and_fp()
    SentinelJournal(str(path)).record(trace, fp, flipped=False, mode="shadow")

    entry = json.loads(path.read_text(encoding="utf-8").strip())
    assert "Gomu Gomu" not in json.dumps(entry)
    assert len(entry["fact_hash"]) == 16


def test_un_chemin_impossible_ne_leve_pas(tmp_path):
    from core.domain.services.swarm.journal import SentinelJournal

    # Un fichier là où le journal attend un dossier : l'écriture échouera.
    blocker = tmp_path / "blocker"
    blocker.write_text("x", encoding="utf-8")
    journal = SentinelJournal(str(blocker / "sentinel.jsonl"))
    trace, fp = _trace_and_fp()

    journal.record(trace, fp, flipped=False, mode="active")  # ne doit pas lever
