from unittest.mock import MagicMock

ROLES = {"Expert Lore": "véracité du lore", "Expert Visuel": "cohérence visuelle"}
R1 = {"Expert Lore": 0.2, "Expert Visuel": 0.9}


def test_les_votes_revises_sont_rendus():
    from core.domain.services.swarm.revision import (
        SwarmRevisionVotes,
        run_revision_round,
    )

    engine = MagicMock()
    engine.generate_structured.return_value = SwarmRevisionVotes(
        votes={"Expert Lore": 0.15, "Expert Visuel": 0.88}
    )

    result = run_revision_round(
        engine,
        fact="Un fait",
        media="Une œuvre",
        roles=ROLES,
        round1_votes=R1,
        consensus_score=0.74,
    )

    assert result == {"Expert Lore": 0.15, "Expert Visuel": 0.88}


def test_le_prompt_expose_le_decompte_et_le_vote_de_chacun():
    from core.domain.services.swarm.revision import (
        SwarmRevisionVotes,
        run_revision_round,
    )

    engine = MagicMock()
    engine.generate_structured.return_value = SwarmRevisionVotes(votes={})

    run_revision_round(
        engine,
        fact="Un fait",
        media="Une œuvre",
        roles=ROLES,
        round1_votes=R1,
        consensus_score=0.74,
    )

    prompt = engine.generate_structured.call_args.kwargs["prompt"]
    assert "0.74" in prompt
    assert "Expert Lore" in prompt
    assert "0.2" in prompt


def test_un_moteur_en_echec_rend_un_dict_vide():
    from core.domain.services.swarm.revision import run_revision_round

    engine = MagicMock()
    engine.generate_structured.side_effect = RuntimeError("brain injoignable")

    assert (
        run_revision_round(
            engine,
            fact="f",
            media="m",
            roles=ROLES,
            round1_votes=R1,
            consensus_score=0.74,
        )
        == {}
    )


def test_une_reponse_illisible_rend_un_dict_vide():
    from core.domain.services.swarm.revision import run_revision_round

    engine = MagicMock()
    engine.generate_structured.return_value = "pas un modele"

    assert (
        run_revision_round(
            engine,
            fact="f",
            media="m",
            roles=ROLES,
            round1_votes=R1,
            consensus_score=0.74,
        )
        == {}
    )


def test_un_dict_brut_est_accepte():
    from core.domain.services.swarm.revision import run_revision_round

    engine = MagicMock()
    engine.generate_structured.return_value = {"votes": {"Expert Lore": 0.3}}

    result = run_revision_round(
        engine,
        fact="f",
        media="m",
        roles=ROLES,
        round1_votes=R1,
        consensus_score=0.74,
    )
    assert result == {"Expert Lore": 0.3}


def test_les_votes_hors_bornes_sont_ignores():
    from core.domain.services.swarm.revision import (
        SwarmRevisionVotes,
        run_revision_round,
    )

    engine = MagicMock()
    engine.generate_structured.return_value = SwarmRevisionVotes(
        votes={"Expert Lore": 1.8, "Expert Visuel": 0.5}
    )

    result = run_revision_round(
        engine,
        fact="f",
        media="m",
        roles=ROLES,
        round1_votes=R1,
        consensus_score=0.74,
    )
    assert result == {"Expert Visuel": 0.5}


def test_sans_moteur_rend_un_dict_vide():
    from core.domain.services.swarm.revision import run_revision_round

    assert (
        run_revision_round(
            None,
            fact="f",
            media="m",
            roles=ROLES,
            round1_votes=R1,
            consensus_score=0.74,
        )
        == {}
    )
