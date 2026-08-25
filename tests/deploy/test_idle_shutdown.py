"""Décision d'extinction de la VM Suwayomi.

Cette logique est en Python et pas en bash précisément pour être ici. Du bash
sur une VM est du code que personne ne relit et que rien ne vérifie — c'est
exactement là que ce genre de mécanisme pourrit en silence, et c'est ce qui a
laissé un job nocturne brûler quatre heures de GPU par nuit pendant des
semaines.
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "deploy" / "suwayomi"))

from idle_shutdown import (  # noqa: E402
    ShutdownInputs,
    ShutdownPolicy,
    should_shutdown,
)

POLICY = ShutdownPolicy(idle_timeout_s=1200, min_uptime_s=300, max_awake_s=21600)


def inputs(**kwargs):
    base = dict(
        idle_seconds=3600.0,
        queue_length=0,
        uptime_seconds=3600.0,
        awake_seconds=3600.0,
    )
    base.update(kwargs)
    return ShutdownInputs(**base)


def test_machine_inactive_et_file_vide_s_eteint():
    decision, reason = should_shutdown(inputs(), POLICY)
    assert decision is True
    assert "inactif" in reason


def test_une_requete_recente_empeche_l_extinction():
    decision, reason = should_shutdown(inputs(idle_seconds=60.0), POLICY)
    assert decision is False
    assert "requête" in reason


def test_une_file_non_vide_empeche_l_extinction():
    """Éteindre ici tuerait un téléchargement en cours. L'inactivité HTTP ne
    dit rien du travail de fond."""
    decision, reason = should_shutdown(inputs(queue_length=3), POLICY)
    assert decision is False
    assert "téléchargement" in reason


def test_une_machine_qui_vient_de_demarrer_ne_s_eteint_pas():
    """Sans ce garde, un réveil peut s'éteindre avant que la première requête
    n'arrive — la machine oscillerait sans jamais servir."""
    decision, reason = should_shutdown(
        inputs(uptime_seconds=120.0, idle_seconds=120.0), POLICY
    )
    assert decision is False
    assert "démarrage" in reason


def test_le_plafond_dur_l_emporte_sur_une_file_pleine():
    """Garde-fou budgétaire : une file énorme maintiendrait sinon la facture
    ouverte indéfiniment."""
    decision, reason = should_shutdown(
        inputs(queue_length=500, idle_seconds=10.0, awake_seconds=25000.0), POLICY
    )
    assert decision is True
    assert "plafond" in reason


def test_le_plafond_dur_respecte_quand_meme_l_uptime_minimal():
    """Un plafond mal configuré ne doit pas produire une machine qui s'éteint
    dès l'allumage."""
    decision, _ = should_shutdown(
        inputs(uptime_seconds=60.0, awake_seconds=99999.0, queue_length=0), POLICY
    )
    assert decision is False


@pytest.mark.parametrize("idle", [1199.0, 1200.0, 1201.0])
def test_la_frontiere_d_inactivite_est_stricte(idle):
    decision, _ = should_shutdown(inputs(idle_seconds=idle), POLICY)
    assert decision is (idle >= 1200.0)


def test_un_journal_absent_vaut_une_inactivite_infinie():
    """Journal introuvable = aucune requête depuis le démarrage. Traiter ce cas
    comme « activité récente » laisserait allumée pour toujours une machine
    réveillée par erreur et jamais sollicitée."""
    decision, _ = should_shutdown(inputs(idle_seconds=float("inf")), POLICY)
    assert decision is True
