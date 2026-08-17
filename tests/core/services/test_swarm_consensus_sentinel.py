from unittest.mock import MagicMock

import pytest

# Le panel complet : il en FAUT sept. Avec le gating MoE, un dissident très
# pertinent porte un poids élevé, donc il tire la moyenne vers le bas avec
# force — il faut assez de masse favorable pour que le consensus reste dans la
# bande [0,70 ; 0,78] malgré lui. Arithmétique vérifiée ci-dessous.
AGENTS = [
    "Expert Visuel",
    "Expert Sonore",
    "Expert Lore",
    "Expert Combat",
    "Expert Émotion",
    "Historien Otaku",
    "Avocat du Diable",
]

SUPPORTERS = [a for a in AGENTS if a not in ("Expert Lore", "Avocat du Diable")]

# Poids bruts : le routeur juge l'Expert Lore central (0.5 -> effectif 0.6,
# au-dessus de RELEVANCE_MIN=0.55), les autres marginaux (0.1 -> effectif 0.28).
# L'Avocat du Diable est forcé à 0.15 par l'orchestrateur, hors routage.
RAW_WEIGHTS = {a: 0.1 for a in SUPPORTERS}
RAW_WEIGHTS["Expert Lore"] = 0.5
RAW_WEIGHTS["Avocat du Diable"] = 0.1

# Votes : l'Expert Lore s'oppose (0.2 -> confiance 0.8), les autres approuvent.
# Score pondéré résultant = 0.7372, soit une marge de 0.0372 : accepté, mais de
# justesse — exactement la tranche où le sentinel doit se réveiller.
VOTES = {a: 0.95 for a in SUPPORTERS}
VOTES["Expert Lore"] = 0.2
VOTES["Avocat du Diable"] = 0.9


def _orchestrator(engine, mode):
    from core.domain.services.swarm.sentinel import MinoritySentinel
    from core.domain.services.swarm_consensus import SwarmConsensusOrchestrator

    orchestrator = SwarmConsensusOrchestrator(
        inference_engine=engine, agent_names=AGENTS
    )
    orchestrator.sentinel = MinoritySentinel(engine, journal=MagicMock(), mode=mode)
    return orchestrator


def _engine(round1_weights, round1_votes, round2_votes):
    """Le moteur répond d'abord à l'évaluation MoE, puis au tour de révision."""
    from core.domain.services.swarm.revision import SwarmRevisionVotes
    from core.domain.services.swarm_consensus import SwarmConsensusEvaluation

    engine = MagicMock()
    engine.generate_structured.side_effect = [
        SwarmConsensusEvaluation(weights=round1_weights, votes=round1_votes),
        SwarmRevisionVotes(votes=round2_votes),
    ]
    return engine


def test_la_precondition_du_scenario_tient():
    """Garde-fou : si l'arithmétique de pondération change, ce test tombe AVANT
    le test de renversement, et dit pourquoi."""
    from core.domain.services.swarm.sentinel import SentinelMode

    engine = _engine(RAW_WEIGHTS, VOTES, VOTES)
    result = _orchestrator(engine, SentinelMode.OFF).get_paxos_diagnostics(
        fact="Un fait douteux", media_title="One Piece"
    )

    score = result["consensus_score"]
    assert score == pytest.approx(0.7372, abs=1e-3), (
        "le scénario doit produire une ACCEPTATION à marge fine ; "
        f"score obtenu = {score}"
    )
    assert result["weights"]["Expert Lore"] == pytest.approx(0.6)


def test_le_faux_fait_accepte_de_justesse_est_renverse():
    from core.domain.services.swarm.sentinel import SentinelMode

    # L'Expert Lore est le seul dissident, le routeur le juge central (0.6),
    # et il TIENT son vote au tour 2 (mêmes votes rendus).
    engine = _engine(RAW_WEIGHTS, VOTES, VOTES)
    result = _orchestrator(engine, SentinelMode.ACTIVE).get_paxos_diagnostics(
        fact="Un fait douteux", media_title="One Piece"
    )

    assert result["sentinel"]["triggered"] is True
    assert result["sentinel"]["flipped"] is True
    assert result["is_recorded"] is False
    assert result["phases"]["learn"]["paxos_state"] == "OVERTURNED"
    assert result["sentinel"]["fingerprint"]["top_dissent_relevance"] == pytest.approx(
        0.6
    )


def test_le_mode_shadow_signale_le_renversement_qu_il_n_applique_pas():
    """`flipped` seul est ambigu en shadow : il vaut toujours False, que le
    décideur ait voulu renverser ou non. Sans `would_flip`, le Swarm Lab ne peut
    pas distinguer « examiné, verdict confirmé » de « renversement envisagé mais
    non appliqué » — or c'est précisément ce que le mode shadow sert à observer.
    """
    from core.domain.services.swarm.sentinel import SentinelMode

    engine = _engine(RAW_WEIGHTS, VOTES, VOTES)  # scénario nominal de renversement
    result = _orchestrator(engine, SentinelMode.SHADOW).get_paxos_diagnostics(
        fact="Un fait douteux", media_title="One Piece"
    )

    assert result["sentinel"]["triggered"] is True
    assert result["sentinel"]["would_flip"] is True
    # …mais rien n'est renversé : c'est tout l'intérêt du mode.
    assert result["sentinel"]["flipped"] is False
    assert result["is_recorded"] is True
    assert result["phases"]["learn"]["paxos_state"] == "DECIDED"


def test_le_dissident_qui_se_rallie_ne_renverse_pas():
    from core.domain.services.swarm.sentinel import SentinelMode

    # Même scénario, mais au tour 2 l'Expert Lore rejoint la majorité.
    rallied = dict(VOTES)
    rallied["Expert Lore"] = 0.9
    engine = _engine(RAW_WEIGHTS, VOTES, rallied)
    result = _orchestrator(engine, SentinelMode.ACTIVE).get_paxos_diagnostics(
        fact="Un fait douteux", media_title="One Piece"
    )

    assert result["sentinel"]["triggered"] is True
    assert result["sentinel"]["flipped"] is False
    assert result["is_recorded"] is True


def test_le_bloc_sentinel_est_toujours_present():
    from core.domain.services.swarm.sentinel import SentinelMode

    engine = MagicMock()
    engine.generate_structured.side_effect = RuntimeError("pas de LLM")
    result = _orchestrator(engine, SentinelMode.ACTIVE).get_paxos_diagnostics(
        fact="Un fait", media_title="Bleach"
    )

    # Le moteur est HS : le consensus retombe sur les votes simulés, et le bloc
    # doit exister quand même — un lab qui affiche le sentinel ne doit jamais
    # tomber sur une clé absente.
    assert set(result["sentinel"]) >= {"triggered", "flipped", "mode"}
    assert result["sentinel"]["flipped"] is False
    assert result["phases"]["learn"]["paxos_state"] in ("DECIDED", "REJECTED")


def test_une_panne_du_tour_2_ne_renverse_jamais():
    """Bug corrigé le 2026-08-06 (spec §5) : c'est CE scénario, indiscernable
    de `test_le_faux_fait_accepte_de_justesse_est_renverse` avant la correction,
    qui aurait dû attraper le bug en conditions réelles. Le tour 1 produit une
    acceptation à marge fine (même RAW_WEIGHTS/VOTES que le scénario nominal),
    mais le tour 2 échoue (timeout du brain) : aucun renversement ne doit se
    produire, et le verdict d'origine (accepté) tient."""
    from core.domain.services.swarm.sentinel import SentinelMode
    from core.domain.services.swarm_consensus import SwarmConsensusEvaluation

    engine = MagicMock()
    engine.generate_structured.side_effect = [
        SwarmConsensusEvaluation(weights=RAW_WEIGHTS, votes=VOTES),
        RuntimeError("brain injoignable au tour 2"),
    ]
    result = _orchestrator(engine, SentinelMode.ACTIVE).get_paxos_diagnostics(
        fact="Un fait douteux", media_title="One Piece"
    )

    assert result["sentinel"]["triggered"] is False
    assert result["sentinel"]["flipped"] is False
    assert result["is_recorded"] is True
    assert result["phases"]["learn"]["paxos_state"] == "DECIDED"


def test_une_reponse_partielle_qui_omet_le_dissident_ne_renverse_pas():
    """Le tour 2 a bien lieu, mais l'Expert Lore (le seul dissident) est absent
    de la réponse : son vote retombe sur celui du tour 1 par repli, mais faute
    d'avoir réellement répondu, il ne compte pas comme ayant tenu."""
    from core.domain.services.swarm.revision import SwarmRevisionVotes
    from core.domain.services.swarm.sentinel import SentinelMode
    from core.domain.services.swarm_consensus import SwarmConsensusEvaluation

    partial_round2 = {a: VOTES[a] for a in SUPPORTERS}  # Expert Lore absent
    engine = MagicMock()
    engine.generate_structured.side_effect = [
        SwarmConsensusEvaluation(weights=RAW_WEIGHTS, votes=VOTES),
        SwarmRevisionVotes(votes=partial_round2),
    ]
    result = _orchestrator(engine, SentinelMode.ACTIVE).get_paxos_diagnostics(
        fact="Un fait douteux", media_title="One Piece"
    )

    assert result["sentinel"]["triggered"] is True
    assert result["sentinel"]["flipped"] is False
    assert result["is_recorded"] is True


def test_le_mode_off_laisse_le_verdict_d_origine():
    from core.domain.services.swarm.sentinel import SentinelMode

    engine = _engine(RAW_WEIGHTS, VOTES, VOTES)
    result = _orchestrator(engine, SentinelMode.OFF).get_paxos_diagnostics(
        fact="Un fait douteux", media_title="One Piece"
    )

    assert result["sentinel"]["triggered"] is False
    assert result["sentinel"]["flipped"] is False
    # Le verdict reste celui du seuil pondéré, jamais OVERTURNED...
    assert result["phases"]["learn"]["paxos_state"] in ("DECIDED", "REJECTED")
    assert result["is_recorded"] == (result["consensus_score"] >= 0.70)
    # ...et surtout : AUCUN second appel au moteur, donc aucun coût ajouté.
    assert engine.generate_structured.call_count == 1
