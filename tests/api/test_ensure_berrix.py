"""`ensure_berrix` : le primitif partage par TOUTES les fonctionnalites payantes.

Il n'etait garde par rien (constat du TODO, « nouveau primitif partage par
toutes les fonctionnalites payantes, n'est garde par rien »), alors qu'il
decide seul si un utilisateur est refuse ou servi, sur chaque route qui coute
du GPU.

Sa raison d'etre tient en une phrase de sa docstring : **verifier sans rien
ecrire**. Le debit n'a lieu qu'APRES production du resultat, via
`deduct_berrix`, pour qu'une panne d'infrastructure ne soit jamais facturee.
C'est cette separation que ces tests protegent -- et elle n'est pas theorique :
le 2026-09-08, `akinetix_rl` s'est revele prelever 12 Bx pour un moteur CPU
gratuit, faute d'avoir jamais ete mesure.

Le code est correct aujourd'hui : aucun de ces tests n'echoue naturellement.
La morsure de chacun est donc prouvee par mutation, ci-dessous dans les
docstrings, plutot que par un rouge initial.
"""

import pytest
from animetix.api.billing import PaymentRequired, ensure_berrix
from animetix.models import Profile
from django.contrib.auth.models import AnonymousUser, User


@pytest.fixture
def payeur(db):
    """Un utilisateur dont le portefeuille est approvisionne a 100 Bx.

    Le profil est cree par le signal `ensure_user_profile` a la creation de
    l'utilisateur ; on ne fait qu'en fixer le solde.
    """

    def _make(balance=100):
        user = User.objects.create_user(username=f"payeur{balance}", password="pw")
        Profile.objects.filter(user=user).update(wallet_balance=balance)
        return user

    return _make


def test_a_solvent_user_passes_without_being_charged(payeur):
    """LE test de ce module : le controle ne doit RIEN ecrire.

    Mutation qui le fait tomber : remplacer l'appel par `deduct_berrix`. Sans
    cette assertion, un controle qui debite passerait -- et facturerait un
    travail qui n'a pas encore eu lieu, donc aussi les pannes.
    """
    user = payeur(100)

    ensure_berrix(user, 12)

    assert Profile.objects.get(user=user).wallet_balance == 100


def test_an_insolvent_user_is_refused(payeur):
    """Mutation : `<` -> `>`, ou retirer le test de solde."""
    user = payeur(5)

    with pytest.raises(PaymentRequired):
        ensure_berrix(user, 12)


def test_a_balance_exactly_equal_to_the_price_is_enough(payeur):
    """La borne, et elle se trompe dans le sens couteux : `<=` au lieu de `<`
    refuserait une demande parfaitement payable, en 402, sans qu'aucun autre
    test ne bouge."""
    user = payeur(12)

    ensure_berrix(user, 12)

    assert Profile.objects.get(user=user).wallet_balance == 12


def test_an_anonymous_user_is_refused_before_any_database_lookup(db):
    """Un anonyme n'a pas de profil : sans le garde d'authentification, la
    ligne suivante leverait `Profile.DoesNotExist` -- un 500 la ou l'API doit
    rendre 402. Le message compte aussi, il est montre a l'utilisateur."""
    with pytest.raises(PaymentRequired) as info:
        ensure_berrix(AnonymousUser(), 1)

    assert "connect" in str(info.value).lower()


def test_a_free_action_still_requires_authentication(payeur):
    """Prix zero : le solde suffit toujours, mais l'anonymat reste refuse.

    Sans ce test, on pourrait « optimiser » en sortant tot quand `amount` vaut
    0, et ouvrir une route payante aux anonymes des qu'un prix tombe a zero.
    """
    ensure_berrix(payeur(0), 0)

    with pytest.raises(PaymentRequired):
        ensure_berrix(AnonymousUser(), 0)
