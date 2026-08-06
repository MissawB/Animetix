import pytest


def _trace(votes, *, score=0.74, accepted=True):
    from core.domain.services.swarm.debate import AgentVote, DebateTrace

    return DebateTrace(
        fact="Luffy possède le Gomu Gomu no Mi.",
        media="One Piece",
        votes=tuple(AgentVote(*v) for v in votes),
        consensus_score=score,
        threshold=0.70,
        accepted=accepted,
    )


def test_marge_est_signee_par_rapport_au_seuil():
    from core.domain.services.swarm.debate import extract_fingerprint

    fp = extract_fingerprint(_trace([("Expert Lore", 0.9, 0.9, 0.8)], score=0.74))
    assert fp.margin == pytest.approx(0.04)
    assert fp.accepted is True


def test_aucun_opposant_donne_une_minorite_vide():
    from core.domain.services.swarm.debate import extract_fingerprint

    fp = extract_fingerprint(
        _trace([("Expert Lore", 0.9, 0.9, 0.8), ("Expert Visuel", 0.8, 0.8, 0.5)])
    )
    assert fp.minority_size == 0
    assert fp.top_dissent_relevance == 0.0
    assert fp.top_dissent_confidence == 0.0


def test_opposant_compte_et_sa_confiance_est_l_inverse_du_vote():
    from core.domain.services.swarm.debate import extract_fingerprint

    fp = extract_fingerprint(
        _trace([("Expert Lore", 0.2, 0.2, 0.9), ("Expert Visuel", 0.9, 0.9, 0.4)])
    )
    assert fp.minority_size == 1
    assert fp.minority_confidence == pytest.approx(0.8)
    assert fp.minority_relevance == pytest.approx(0.9)


def test_avocat_du_diable_n_est_jamais_compte_comme_minorite():
    from core.domain.services.swarm.debate import extract_fingerprint

    fp = extract_fingerprint(
        _trace([("Avocat du Diable", 0.05, 0.05, 0.9), ("Expert Lore", 0.9, 0.9, 0.8)])
    )
    assert fp.minority_size == 0
    assert fp.top_dissent_relevance == 0.0


def test_le_meilleur_dissident_est_le_plus_pertinent():
    from core.domain.services.swarm.debate import extract_fingerprint

    # revised=True : ces deux agents ont RÉELLEMENT répondu au tour 2 (et tenu
    # leur position à l'identique), donc éligibles au statut de dissident tenu.
    fp = extract_fingerprint(
        _trace(
            [
                ("Expert Visuel", 0.3, 0.3, 0.35, True),
                ("Expert Lore", 0.1, 0.1, 0.95, True),
            ]
        )
    )
    assert fp.top_dissent_relevance == pytest.approx(0.95)
    assert fp.top_dissent_confidence == pytest.approx(0.9)
    assert fp.top_dissent_drift == pytest.approx(0.0)


def test_dissident_qui_s_erode_a_un_drift_positif():
    from core.domain.services.swarm.debate import extract_fingerprint

    fp = extract_fingerprint(_trace([("Expert Lore", 0.10, 0.35, 0.9, True)]))
    assert fp.top_dissent_drift == pytest.approx(0.25)


def test_un_dissident_absent_du_tour_2_ne_compte_jamais_comme_tenu():
    """Bug corrigé le 2026-08-06 (spec §5) : un agent absent de la réponse du
    tour 2 retombe sur son vote du tour 1 (`revised=False`, le défaut), donc un
    drift nul -- mais un drift nul par SILENCE n'est pas un drift nul par
    CONVICTION. Sans ce garde-fou, un timeout du brain transformerait
    silencieusement une acceptation en rejet."""
    from core.domain.services.swarm.debate import extract_fingerprint

    fp = extract_fingerprint(_trace([("Expert Lore", 0.2, 0.2, 0.9)]))  # revised=False
    assert fp.minority_size == 1  # reste compté comme opposant...
    assert fp.top_dissent_relevance == 0.0  # ...mais jamais comme "tenu"
    assert fp.top_dissent_confidence == 0.0
    assert fp.top_dissent_drift == 0.0


def test_dissident_qui_se_rallie_ne_tient_plus_donc_disparait():
    from core.domain.services.swarm.debate import extract_fingerprint

    fp = extract_fingerprint(
        _trace([("Expert Lore", 0.2, 0.95, 0.9), ("Expert Visuel", 0.9, 0.9, 0.4)])
    )
    assert fp.top_dissent_relevance == 0.0
    assert fp.conformity == pytest.approx(1.0)


def test_churn_et_conformite():
    from core.domain.services.swarm.debate import extract_fingerprint

    fp = extract_fingerprint(
        _trace(
            [
                ("Expert Lore", 0.2, 0.95, 0.9),
                ("Expert Visuel", 0.3, 0.3, 0.5),
                ("Historien Otaku", 0.9, 0.9, 0.6),
            ]
        )
    )
    assert fp.revision_churn == pytest.approx(1 / 3)
    assert fp.conformity == pytest.approx(0.5)


def test_trace_sans_vote_ne_leve_pas():
    from core.domain.services.swarm.debate import extract_fingerprint

    fp = extract_fingerprint(_trace([]))
    assert fp.minority_size == 0
    assert fp.revision_churn == 0.0
    assert fp.conformity == 0.0
