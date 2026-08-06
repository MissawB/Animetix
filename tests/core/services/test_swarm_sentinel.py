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
    outcome = _review(
        MinoritySentinel(engine, journal=MagicMock(), mode=SentinelMode.ACTIVE)
    )

    assert outcome.triggered is True
    assert outcome.flipped is True
    assert outcome.fingerprint is not None


def test_le_mode_shadow_examine_mais_ne_renverse_pas():
    from core.domain.services.swarm.sentinel import MinoritySentinel, SentinelMode

    engine = _engine_returning({"Expert Lore": 0.15, "Expert Visuel": 0.95})
    outcome = _review(
        MinoritySentinel(engine, journal=MagicMock(), mode=SentinelMode.SHADOW)
    )

    assert outcome.triggered is True
    assert outcome.flipped is False
    engine.generate_structured.assert_called_once()


def test_le_mode_off_n_appelle_pas_le_moteur():
    from core.domain.services.swarm.sentinel import MinoritySentinel, SentinelMode

    engine = _engine_returning({})
    outcome = _review(
        MinoritySentinel(engine, journal=MagicMock(), mode=SentinelMode.OFF)
    )

    assert outcome.triggered is False
    assert outcome.flipped is False
    engine.generate_structured.assert_not_called()


def test_un_consensus_franc_n_appelle_pas_le_moteur():
    from core.domain.services.swarm.sentinel import MinoritySentinel, SentinelMode

    engine = _engine_returning({})
    outcome = _review(
        MinoritySentinel(engine, journal=MagicMock(), mode=SentinelMode.ACTIVE),
        consensus_score=0.95,
    )

    assert outcome.triggered is False
    engine.generate_structured.assert_not_called()


def test_un_rejet_n_appelle_pas_le_moteur():
    from core.domain.services.swarm.sentinel import MinoritySentinel, SentinelMode

    engine = _engine_returning({})
    outcome = _review(
        MinoritySentinel(engine, journal=MagicMock(), mode=SentinelMode.ACTIVE),
        consensus_score=0.55,
        accepted=False,
    )

    assert outcome.triggered is False
    engine.generate_structured.assert_not_called()


def test_le_ralliement_du_dissident_annule_le_renversement():
    from core.domain.services.swarm.sentinel import MinoritySentinel, SentinelMode

    # L'Expert Lore s'opposait, puis se rallie au tour 2 -> plus de dissident tenu.
    engine = _engine_returning({"Expert Lore": 0.92, "Expert Visuel": 0.95})
    outcome = _review(
        MinoritySentinel(engine, journal=MagicMock(), mode=SentinelMode.ACTIVE)
    )

    assert outcome.triggered is True
    assert outcome.flipped is False


def test_l_avocat_du_diable_seul_opposant_ne_renverse_jamais():
    from core.domain.services.swarm.sentinel import MinoritySentinel, SentinelMode

    engine = _engine_returning({"Expert Lore": 0.95, "Expert Visuel": 0.95})
    outcome = _review(
        MinoritySentinel(engine, journal=MagicMock(), mode=SentinelMode.ACTIVE),
        votes={"Expert Lore": 0.95, "Expert Visuel": 0.95, "Avocat du Diable": 0.02},
    )

    assert outcome.flipped is False


def test_une_exception_interne_laisse_le_verdict_intact():
    """Protège la DERNIÈRE ligne de défense : le `except Exception` de
    `MinoritySentinel.review`. Le tour 2 doit RÉUSSIR (moteur exploitable,
    `run_revision_round` renvoie un dict) pour que l'exécution atteigne
    l'appel au décideur -- c'est LUI qui casse ici. Un moteur en échec (comme
    dans `test_un_tour_2_en_echec_ne_renverse_jamais`) fait sortir `review()`
    avant même d'appeler le décideur (`revised is None`), donc ne couvre PAS
    ce `except`. Si ce test recommence à passer sans que `decider.should_flip`
    ait été appelé, il ne protège plus rien : ne pas le re-vider."""
    from core.domain.services.swarm.sentinel import MinoritySentinel, SentinelMode

    engine = _engine_returning({"Expert Lore": 0.15, "Expert Visuel": 0.95})
    decider = MagicMock()
    decider.should_flip.side_effect = RuntimeError("decideur casse")
    journal = MagicMock()

    outcome = _review(
        MinoritySentinel(
            engine, decider=decider, journal=journal, mode=SentinelMode.ACTIVE
        )
    )

    assert decider.should_flip.called is True
    assert outcome.triggered is False
    assert outcome.flipped is False


def test_le_mode_est_lu_dans_l_environnement(monkeypatch):
    from core.domain.services.swarm.sentinel import MinoritySentinel, SentinelMode

    monkeypatch.setenv("SWARM_SENTINEL_MODE", "shadow")
    assert (
        MinoritySentinel(MagicMock(), journal=MagicMock()).mode is SentinelMode.SHADOW
    )

    monkeypatch.setenv("SWARM_SENTINEL_MODE", "active")
    assert (
        MinoritySentinel(MagicMock(), journal=MagicMock()).mode is SentinelMode.ACTIVE
    )

    # Valeur inconnue -> shadow (défaut révisé le 2026-08-06, spec §8) : le
    # journal qui justifie les seuils n'écrit rien sur Cloud Run tant qu'on n'a
    # pas réparé son chemin, donc `active` ne doit jamais être le filet de secours.
    monkeypatch.setenv("SWARM_SENTINEL_MODE", "n_importe_quoi")
    assert (
        MinoritySentinel(MagicMock(), journal=MagicMock()).mode is SentinelMode.SHADOW
    )

    monkeypatch.delenv("SWARM_SENTINEL_MODE", raising=False)
    assert (
        MinoritySentinel(MagicMock(), journal=MagicMock()).mode is SentinelMode.SHADOW
    )


def test_un_tour_2_en_echec_ne_renverse_jamais():
    """Bug corrigé le 2026-08-06 (spec §5) : un moteur en échec au tour 2 ne
    doit jamais renverser une acceptation en bande fine. Avant le fix, `{}`
    faisait retomber tous les votes sur le tour 1 (drift=0 partout), ce qui se
    lisait comme « tout le monde a tenu » et déclenchait un renversement -- un
    simple timeout du brain transformait silencieusement une acceptation en
    rejet, sur un endpoint facturé."""
    from core.domain.services.swarm.sentinel import MinoritySentinel, SentinelMode

    engine = MagicMock()
    engine.generate_structured.side_effect = RuntimeError("brain HS au tour 2")
    outcome = _review(
        MinoritySentinel(engine, journal=MagicMock(), mode=SentinelMode.ACTIVE)
    )

    assert outcome.triggered is False
    assert outcome.flipped is False


def test_une_reponse_partielle_qui_omet_le_dissident_ne_renverse_pas():
    """Le dissident pertinent (Expert Lore) est absent de la réponse du tour 2 :
    son vote retombe sur celui du tour 1 (drift nul par repli), mais faute
    d'avoir RÉELLEMENT répondu (`revised=False`), il ne doit jamais compter
    comme ayant « tenu »."""
    from core.domain.services.swarm.sentinel import MinoritySentinel, SentinelMode

    # Seul Expert Visuel répond au tour 2 ; Expert Lore (le dissident) est absent.
    engine = _engine_returning({"Expert Visuel": 0.95})
    outcome = _review(
        MinoritySentinel(engine, journal=MagicMock(), mode=SentinelMode.ACTIVE)
    )

    assert outcome.triggered is True
    assert outcome.flipped is False
