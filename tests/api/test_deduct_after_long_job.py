"""Le débit vient après le travail ; le travail d'un lab lourd dure des minutes.

Prod, 2026-09-19 : une traduction manga réussie en 13 min (OCR, 27B,
inpainting 200) puis 500 au débit — Neon avait fermé la connexion inactive du
fil (« SSL connection has been closed unexpectedly »). L'utilisateur n'a rien
reçu, rien payé, le GPU a travaillé pour rien. `deduct_berrix` rouvre la
connexion et réessaie une fois ; il ne débite jamais deux fois.
"""

from unittest.mock import patch

import pytest
from animetix.api import billing
from animetix.models import Profile, WalletTransaction
from django.db import OperationalError


@pytest.fixture
def user(django_user_model):
    u = django_user_model.objects.create_user("longjob", password="x")
    Profile.objects.update_or_create(user=u, defaults={"wallet_balance": 200})
    return u


@pytest.mark.django_db(transaction=True)
def test_a_dead_connection_is_reopened_and_the_charge_lands_once(user):
    real = billing._debiter
    calls = {"n": 0}

    def flaky(u, amount, description):
        calls["n"] += 1
        if calls["n"] == 1:
            raise OperationalError("SSL connection has been closed unexpectedly")
        return real(u, amount, description)

    with (
        patch.object(billing, "_debiter", side_effect=flaky),
        patch.object(billing.connection, "close") as close,
    ):
        billing.deduct_berrix(user, 50, "Manga Translator: French")

    assert close.call_count >= 1  # close_if_unusable_or_obsolete peut déjà fermer
    assert calls["n"] == 2
    assert Profile.objects.get(user=user).wallet_balance == 150
    assert WalletTransaction.objects.filter(user=user).count() == 1


@pytest.mark.django_db
def test_a_healthy_connection_charges_once_without_retry(user):
    with patch.object(billing, "_debiter", wraps=billing._debiter) as debiter:
        billing.deduct_berrix(user, 20, "Depth")
    assert debiter.call_count == 1
    assert Profile.objects.get(user=user).wallet_balance == 180


@pytest.mark.django_db(transaction=True)
def test_a_connection_dead_twice_gives_up_and_charges_nothing(user):
    with (
        patch.object(
            billing,
            "_debiter",
            side_effect=OperationalError("server closed the connection"),
        ),
        patch.object(billing.connection, "close"),
    ):
        with pytest.raises(OperationalError):
            billing.deduct_berrix(user, 50, "Manga Translator: French")
    assert Profile.objects.get(user=user).wallet_balance == 200
