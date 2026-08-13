"""Le mode stub credite sans jeton : il ne doit exister qu'en developpement.

`REWARDED_ADS_PROVIDER` ne peut pas servir d'interrupteur de securite : on a de
bonnes raisons de NE PAS le poser en production (tant qu'AdSense n'est pas
valide, le poser exige un jeton et bloque la recharge). Le mode stub est donc
l'etat normal de la production, et il creditait 41 Bx a chaque POST sans preuve.
C'est a l'appelant Django de dire s'il est en developpement.
"""

import pytest
from core.domain.services.rewarded_ad_verifier import verify_rewarded_ad


@pytest.fixture(autouse=True)
def _sans_reseau_configure(monkeypatch):
    """Mode stub : aucun reseau rewarded configure."""
    monkeypatch.delenv("REWARDED_ADS_PROVIDER", raising=False)


def test_le_stub_ne_credite_pas_quand_il_n_est_pas_autorise():
    assert verify_rewarded_ad(None, stub_autorise=False) is False


def test_le_stub_credite_en_developpement():
    assert verify_rewarded_ad(None, stub_autorise=True) is True


def test_le_stub_est_refuse_par_defaut():
    """Fail-closed : un appelant qui oublie l'argument ne doit pas crediter."""
    assert verify_rewarded_ad(None) is False


def test_un_reseau_reel_exige_un_jeton_meme_en_developpement(monkeypatch):
    monkeypatch.setenv("REWARDED_ADS_PROVIDER", "google_ad_manager")
    assert verify_rewarded_ad(None, stub_autorise=True) is False


def test_un_reseau_reel_refuse_aussi_un_jeton_non_verifie(monkeypatch):
    """La verification de signature n'est pas implementee : fail-closed."""
    monkeypatch.setenv("REWARDED_ADS_PROVIDER", "google_ad_manager")
    assert verify_rewarded_ad("jeton-quelconque", stub_autorise=True) is False
