# -*- coding: utf-8 -*-
"""
Tests unitaires pour les modules d'IA de Quatrième Génération (SOTA 2030+) d'Animetix.
Couvre QuantumCognitivePreferenceModel, SwarmConsensusOrchestrator, et CounterfactualConversationSimulator.
"""

from unittest.mock import MagicMock  # noqa: E402

import numpy as np  # noqa: E402
import pytest  # noqa: E402


# ==========================================
# 1. TESTS COGNITION QUANTIQUE (BORN'S RULE & NON-COMMUTATIVITÉ)
# ==========================================
def test_quantum_cognitive_model():
    from core.domain.services.quantum_cognitive_model import (  # noqa: E402
        QuantumCognitivePreferenceModel,
    )

    np.random.seed(42)
    model = QuantumCognitivePreferenceModel(dimension=4)

    # 1. Norme de l'état d'esprit doit être 1.0
    norm = np.linalg.norm(model.state)
    assert pytest.approx(norm) == 1.0

    # 2. Mesure de préférence via règle de Born
    prob_shonen, outcome_shonen = model.measure_preference("shonen")
    assert 0.0 <= prob_shonen <= 1.0

    # L'état doit s'effondrer et rester normalisé
    new_norm = np.linalg.norm(model.state)
    assert pytest.approx(new_norm) == 1.0


def test_quantum_order_effects():
    from core.domain.services.quantum_cognitive_model import (  # noqa: E402
        QuantumCognitivePreferenceModel,
    )

    np.random.seed(42)
    model = QuantumCognitivePreferenceModel(dimension=4)

    # Démonstration sémantique de non-commutativité (effet d'ordre)
    # Mesurer Ghibli puis Seinen donne une probabilité différente de Seinen puis Ghibli
    p_ba, p_ab = model.order_effects_demonstration("ghibli", "seinen")

    # La non-commutativité implique que l'état d'arrivée et les probabilités dépendent de l'ordre de mesure
    assert not np.isclose(
        p_ba, p_ab
    ), f"Order effects not demonstrated: p_ba={p_ba}, p_ab={p_ab}"


# ==========================================
# 2. TESTS SWARM CONSENSUS ORCHESTRATOR (PAXOS)
# ==========================================
def test_swarm_consensus_paxos():
    """Repli hors-LLM de la voie SERVIE (`get_paxos_diagnostics`) : le verdict
    doit être valide ET déterministe, pas un tirage aléatoire.

    Ce test visait `propose_fact()` jusqu'au 2026-08-16 ; cette méthode était du
    code mort (aucun appelant hors tests) et a été supprimée. La propriété
    testée, elle, reste vraie et vaut pour la seule voie réellement servie —
    d'où la réécriture plutôt que la suppression.
    """
    from core.domain.services.swarm_consensus import (  # noqa: E402
        SwarmConsensusOrchestrator,
    )

    orchestrator = SwarmConsensusOrchestrator(
        agent_names=["Expert Visuel", "Expert Sonore", "Expert Lore"]
    )

    fact = "L'animation de Demon Slayer par Ufotable présente des graphismes et des couleurs époustouflantes, soutenue par un scénario et un lore d'exception."
    result = orchestrator.get_paxos_diagnostics(fact=fact, media_title="Demon Slayer")

    assert isinstance(result["is_recorded"], bool)
    assert 0.0 <= result["consensus_score"] <= 1.0

    # Même fait -> mêmes votes et même score. On ne compare PAS le dict entier :
    # la phase `prepare` tire la disponibilité des agents au hasard (np.random),
    # c'est du décor, pas la décision.
    again = orchestrator.get_paxos_diagnostics(fact=fact, media_title="Demon Slayer")
    assert again["votes"] == result["votes"]
    assert again["consensus_score"] == result["consensus_score"]
    assert again["is_recorded"] == result["is_recorded"]


# ==========================================
# 3. TESTS SIMULATEUR CONTREFACTUEL
# ==========================================
def test_counterfactual_conversation_simulator():
    from core.domain.entities.ai_schemas import InferenceResponse  # noqa: E402
    from core.domain.services.counterfactual_simulator import (  # noqa: E402
        CounterfactualConversationSimulator,
    )

    mock_engine = MagicMock()
    mock_engine.generate.side_effect = [
        InferenceResponse(
            text="Réponse alternative : Steins;Gate intègre une ligne temporelle complexe."
        ),  # response
        InferenceResponse(text="0.92"),  # judge utility score
    ]

    simulator = CounterfactualConversationSimulator(inference_engine=mock_engine)

    actual_dialogue = [
        {"role": "user", "content": "Recommande un anime de voyage temporel."},
        {"role": "assistant", "content": "Je te conseille Erased."},
    ]

    result = simulator.simulate_counterfactual_path(
        actual_dialogue=actual_dialogue,
        what_if_query="Et si on demandait Steins;Gate ?",
    )

    assert result["what_if_query"] == "Et si on demandait Steins;Gate ?"
    assert "Steins;Gate" in result["alternative_response"]
    assert result["alternative_utility"] == 0.92
    assert result["counterfactual_regret"] == pytest.approx(0.07)  # 0.92 - 0.85 = 0.07


# Les deux tests LLM de `propose_fact()` (succès et repli sur exception) ont été
# supprimés le 2026-08-16 avec la méthode elle-même. Leurs propriétés sont
# couvertes sur la voie servie par `tests/core/services/test_swarm_consensus_sentinel.py` :
# consommation des votes du LLM en un seul appel (`test_la_precondition_du_scenario_tient`,
# `test_le_mode_off_laisse_le_verdict_d_origine` qui asserte `call_count == 1`) et
# repli sans crash quand le moteur lève (`test_le_bloc_sentinel_est_toujours_present`).
