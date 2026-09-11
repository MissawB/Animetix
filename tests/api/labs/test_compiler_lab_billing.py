"""Le Compiler Lab facturait le premier clic, qui ne pouvait QUE echouer.

Audit du 2026-09-10. Trois faits qui ne prennent leur sens qu'ensemble :

1. `action="compile"` appelle `deduct_berrix` **avant** de comparer le nom de
   fonction a sa liste blanche ;
2. la liste blanche vaut `cosine_similarity` / `euclidean_distance` /
   `vector_norm` ;
3. le champ de la page est pre-rempli avec `semantic_cosine_opt`, qui n'en fait
   pas partie.

Donc le parcours par defaut -- ouvrir la page, cliquer -- preleve 20 Bx et rend
400 « Function not allowed ». Ce n'est pas un cas limite, c'est le seul chemin
qu'un visiteur emprunte sans rien savoir.

Le depot a deja tranche ce meme arbitrage neuf fois (soundscape, S2S, clonage
vocal, FateZero, image-to-3D, cinematic...) : `ensure_berrix` d'abord, qui
refuse tot sans ecrire, `deduct_berrix` une fois le service rendu.

Comme pour `test_manga_voice_billing`, on mesure le SOLDE et non un
`deduct_berrix` patche : le portefeuille dit ce que l'utilisateur a paye, et le
resterait si la facturation revenait par un autre chemin.
"""

import pytest
from animetix.models import Profile
from core.domain.services.berrix_economy import FEATURE_BX_COSTS
from django.urls import reverse

COUT = FEATURE_BX_COSTS["singularity_basic"]
SOLDE_INITIAL = COUT * 3


@pytest.fixture
def compilatrice(django_user_model):
    user = django_user_model.objects.create_user("compilatrice", password="x")
    Profile.objects.update_or_create(
        user=user, defaults={"wallet_balance": SOLDE_INITIAL}
    )
    return user


def _solde(user):
    return Profile.objects.get(user=user).wallet_balance


def _compiler(api_client, user, nom):
    api_client.force_authenticate(user=user)
    return api_client.post(
        reverse("api_singularity_lab"),
        {"action": "compile", "function_name": nom},
        format="json",
    )


@pytest.mark.django_db
def test_un_noyau_refuse_ne_se_facture_pas(api_client, compilatrice):
    """Le nom pre-rempli par la page : refuse, donc rien n'est du."""
    reponse = _compiler(api_client, compilatrice, "semantic_cosine_opt")

    assert reponse.status_code == 400
    assert _solde(compilatrice) == SOLDE_INITIAL


@pytest.mark.django_db
def test_un_solde_insuffisant_est_refuse_avant_le_travail(api_client, compilatrice):
    """`ensure_berrix` doit refuser tot -- 402, et aucun noyau compile."""
    Profile.objects.filter(user=compilatrice).update(wallet_balance=0)

    reponse = _compiler(api_client, compilatrice, "cosine_similarity")

    assert reponse.status_code == 402
    assert _solde(compilatrice) == 0


@pytest.mark.django_db
def test_un_noyau_valide_se_facture_bien(api_client, compilatrice):
    """La contre-epreuve : sans elle, ne plus jamais debiter passerait le test."""
    reponse = _compiler(api_client, compilatrice, "cosine_similarity")

    assert reponse.status_code == 200
    assert _solde(compilatrice) == SOLDE_INITIAL - COUT
