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


def test_un_moteur_en_echec_rend_none():
    """Corrigé le 2026-08-06 : `{}` laissait croire à l'appelant qu'aucun agent
    ne s'opposait, alors qu'aucun agent n'a simplement répondu. `None` porte
    l'information « aucun signal observé », que seul ce cas doit produire."""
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
        is None
    )


def test_une_reponse_illisible_rend_none():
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
        is None
    )


def test_un_dict_vide_apres_filtrage_des_hors_bornes_rend_none():
    """Tous les votes rendus sont hors [0,1] : après filtrage il ne reste rien
    d'exploitable, exactement le même cas qu'une absence totale de réponse."""
    from core.domain.services.swarm.revision import (
        SwarmRevisionVotes,
        run_revision_round,
    )

    engine = MagicMock()
    engine.generate_structured.return_value = SwarmRevisionVotes(
        votes={"Expert Lore": 1.8, "Expert Visuel": -0.2}
    )

    assert (
        run_revision_round(
            engine,
            fact="f",
            media="m",
            roles=ROLES,
            round1_votes=R1,
            consensus_score=0.74,
        )
        is None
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


def test_le_prompt_ne_fabrique_pas_de_vote_pour_un_agent_surnumeraire():
    """Corrigé le 2026-08-06 : le tally itérait sur `roles`, pas sur
    `round1_votes`. Si `roles` contient plus d'agents que l'essaim réel, le
    prompt annonçait « ton vote au tour 1 : 0.0 » à un agent qui n'a jamais
    voté -- de la donnée inventée dans un prompt qui décide d'un
    renversement."""
    from core.domain.services.swarm.revision import (
        SwarmRevisionVotes,
        run_revision_round,
    )

    roles_plus_large = dict(ROLES, **{"Agent Fantome": "n'a jamais voté"})
    engine = MagicMock()
    engine.generate_structured.return_value = SwarmRevisionVotes(votes={})

    run_revision_round(
        engine,
        fact="Un fait",
        media="Une œuvre",
        roles=roles_plus_large,
        round1_votes=R1,
        consensus_score=0.74,
    )

    prompt = engine.generate_structured.call_args.kwargs["prompt"]
    assert "Agent Fantome" not in prompt
    assert "Expert Lore" in prompt


def test_sans_moteur_rend_none():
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
        is None
    )
