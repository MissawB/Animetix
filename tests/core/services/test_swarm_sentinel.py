from unittest.mock import MagicMock

ROLES = {
    "Expert Lore": "véracité du lore",
    "Expert Visuel": "cohérence visuelle",
    "Avocat du Diable": "scepticisme",
}


def _engine_returning(votes):
    from core.domain.services.swarm.revision import SwarmRevisionVotes

    engine = MagicMock()
    engine.generate_structured.return_value = SwarmRevisionVotes(votes=votes)
    return engine


def _review(sentinel, **overrides):
    kwargs = dict(
        fact="Un fait",
        media="Une œuvre",
        roles=ROLES,
        votes={"Expert Lore": 0.15, "Expert Visuel": 0.95, "Avocat du Diable": 0.1},
        weights={"Expert Lore": 0.9, "Expert Visuel": 0.6, "Avocat du Diable": 0.15},
        consensus_score=0.74,
        threshold=0.70,
        accepted=True,
    )
    kwargs.update(overrides)
    return sentinel.review(**kwargs)


def test_le_cas_nominal_renverse_en_mode_actif():
    from core.domain.services.swarm.sentinel import MinoritySentinel, SentinelMode

    engine = _engine_returning({"Expert Lore": 0.15, "Expert Visuel": 0.95})
    outcome = _review(MinoritySentinel(engine, mode=SentinelMode.ACTIVE))

    assert outcome.triggered is True
    assert outcome.flipped is True
    assert outcome.fingerprint is not None


def test_le_mode_shadow_examine_mais_ne_renverse_pas():
    from core.domain.services.swarm.sentinel import MinoritySentinel, SentinelMode

    engine = _engine_returning({"Expert Lore": 0.15, "Expert Visuel": 0.95})
    outcome = _review(MinoritySentinel(engine, mode=SentinelMode.SHADOW))

    assert outcome.triggered is True
    assert outcome.flipped is False
    engine.generate_structured.assert_called_once()


def test_le_mode_off_n_appelle_pas_le_moteur():
    from core.domain.services.swarm.sentinel import MinoritySentinel, SentinelMode

    engine = _engine_returning({})
    outcome = _review(MinoritySentinel(engine, mode=SentinelMode.OFF))

    assert outcome.triggered is False
    assert outcome.flipped is False
    engine.generate_structured.assert_not_called()


def test_un_consensus_franc_n_appelle_pas_le_moteur():
    from core.domain.services.swarm.sentinel import MinoritySentinel, SentinelMode

    engine = _engine_returning({})
    outcome = _review(
        MinoritySentinel(engine, mode=SentinelMode.ACTIVE), consensus_score=0.95
    )

    assert outcome.triggered is False
    engine.generate_structured.assert_not_called()


def test_un_rejet_n_appelle_pas_le_moteur():
    from core.domain.services.swarm.sentinel import MinoritySentinel, SentinelMode

    engine = _engine_returning({})
    outcome = _review(
        MinoritySentinel(engine, mode=SentinelMode.ACTIVE),
        consensus_score=0.55,
        accepted=False,
    )

    assert outcome.triggered is False
    engine.generate_structured.assert_not_called()


def test_le_ralliement_du_dissident_annule_le_renversement():
    from core.domain.services.swarm.sentinel import MinoritySentinel, SentinelMode

    # L'Expert Lore s'opposait, puis se rallie au tour 2 -> plus de dissident tenu.
    engine = _engine_returning({"Expert Lore": 0.92, "Expert Visuel": 0.95})
    outcome = _review(MinoritySentinel(engine, mode=SentinelMode.ACTIVE))

    assert outcome.triggered is True
    assert outcome.flipped is False


def test_l_avocat_du_diable_seul_opposant_ne_renverse_jamais():
    from core.domain.services.swarm.sentinel import MinoritySentinel, SentinelMode

    engine = _engine_returning({"Expert Lore": 0.95, "Expert Visuel": 0.95})
    outcome = _review(
        MinoritySentinel(engine, mode=SentinelMode.ACTIVE),
        votes={"Expert Lore": 0.95, "Expert Visuel": 0.95, "Avocat du Diable": 0.02},
    )

    assert outcome.flipped is False


def test_une_exception_interne_laisse_le_verdict_intact():
    from core.domain.services.swarm.sentinel import MinoritySentinel, SentinelMode

    engine = MagicMock()
    engine.generate_structured.side_effect = RuntimeError("brain HS")
    decider = MagicMock()
    decider.should_flip.side_effect = RuntimeError("decideur casse")

    outcome = _review(
        MinoritySentinel(engine, decider=decider, mode=SentinelMode.ACTIVE)
    )
    assert outcome.flipped is False


def test_le_mode_est_lu_dans_l_environnement(monkeypatch):
    from core.domain.services.swarm.sentinel import MinoritySentinel, SentinelMode

    monkeypatch.setenv("SWARM_SENTINEL_MODE", "shadow")
    assert MinoritySentinel(MagicMock()).mode is SentinelMode.SHADOW

    monkeypatch.setenv("SWARM_SENTINEL_MODE", "n_importe_quoi")
    assert MinoritySentinel(MagicMock()).mode is SentinelMode.ACTIVE

    monkeypatch.delenv("SWARM_SENTINEL_MODE", raising=False)
    assert MinoritySentinel(MagicMock()).mode is SentinelMode.ACTIVE
