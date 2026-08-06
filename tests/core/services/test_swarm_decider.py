import pytest


def _fp(**overrides):
    """Une empreinte qui satisfait TOUTES les clauses ; chaque test en casse une."""
    from core.domain.services.swarm.debate import DebateFingerprint

    base = dict(
        margin=0.04,
        accepted=True,
        minority_size=1,
        minority_confidence=0.8,
        minority_relevance=0.9,
        revision_churn=0.0,
        conformity=0.0,
        top_dissent_relevance=0.9,
        top_dissent_confidence=0.85,
        top_dissent_drift=0.0,
    )
    base.update(overrides)
    return DebateFingerprint(**base)


def test_le_cas_nominal_renverse():
    from core.domain.services.swarm.decider import RuleBasedDecider

    assert RuleBasedDecider().should_flip(_fp()) is True


def test_un_rejet_n_est_jamais_renverse():
    # Marge volontairement VALIDE (0.04, dans la bande) pour isoler la clause 1 :
    # seul `accepted=False` doit pouvoir expliquer le refus de renverser ici.
    from core.domain.services.swarm.decider import RuleBasedDecider

    assert RuleBasedDecider().should_flip(_fp(accepted=False, margin=0.04)) is False


def test_marge_trop_large_ne_renverse_pas():
    from core.domain.services.swarm.decider import RuleBasedDecider

    assert RuleBasedDecider().should_flip(_fp(margin=0.20)) is False


def test_marge_negative_sur_un_accepte_ne_renverse_pas():
    from core.domain.services.swarm.decider import RuleBasedDecider

    assert RuleBasedDecider().should_flip(_fp(margin=-0.01)) is False


def test_dissident_hors_sujet_ne_renverse_pas():
    from core.domain.services.swarm.decider import RuleBasedDecider

    assert RuleBasedDecider().should_flip(_fp(top_dissent_relevance=0.30)) is False


def test_dissident_peu_convaincu_ne_renverse_pas():
    from core.domain.services.swarm.decider import RuleBasedDecider

    assert RuleBasedDecider().should_flip(_fp(top_dissent_confidence=0.55)) is False


def test_dissident_qui_s_erode_ne_renverse_pas():
    from core.domain.services.swarm.decider import RuleBasedDecider

    assert RuleBasedDecider().should_flip(_fp(top_dissent_drift=0.25)) is False


def test_absence_de_dissident_ne_renverse_pas():
    from core.domain.services.swarm.decider import RuleBasedDecider

    fp = _fp(
        minority_size=0,
        top_dissent_relevance=0.0,
        top_dissent_confidence=0.0,
    )
    assert RuleBasedDecider().should_flip(fp) is False


@pytest.mark.parametrize("margin", [0.0, 0.08])
def test_les_bornes_de_la_bande_sont_inclusives(margin):
    from core.domain.services.swarm.decider import RuleBasedDecider

    assert RuleBasedDecider().should_flip(_fp(margin=margin)) is True
