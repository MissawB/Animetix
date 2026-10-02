"""L'Arene debite AVANT le combat, et ne rembourse pas quand il echoue.

Constate le 2026-09-09 en couvrant `run_vs_battle` (45 % au releve, la fonction
entiere entre les lignes 97 et 166 non exercee) :

    deduct_berrix(request.user, FEATURE_BX_COSTS["vs_battle"], ...)   # 12 Bx
    try:
        result = vs_service.run_battle(...)
    except Exception:
        return Response({...}, status=500)          # aucun remboursement

Le pretexte du placement est ecrit dans le code -- « Kept outside the try below
so PaymentRequired propagates as 402, not 500 » -- et il est juste sur le
principe. Mais il concerne la propagation de l'exception, PAS l'ordre : le depot
a deja un motif qui satisfait les deux, et il est utilise dans trois modules de
labs (`audio.py`, `manga.py`, `spatial.py`), commente en toutes lettres dans
`MangaCleanLabView` :

    « controle AVANT (lecture seule), debit APRES le travail »

`ensure_berrix` verifie le solde et leve 402 sans rien ecrire, puis
`deduct_berrix` prelevé une fois le travail rendu, hors du `try`. L'Arene est le
seul appel GPU factureeux a ne pas suivre cette convention.

Ce n'est pas un cas de laboratoire : `run_battle` passe par le brain GPU, qui
DORT par defaut et rend 404 le temps d'un demarrage a froid. Un joueur perdait
donc 12 Bx pour une erreur 500, sans trace ni recours.

Comme pour `test_akinetix_rl_honesty`, on mesure le SOLDE et non un
`deduct_berrix` patche : le portefeuille dit ce que le joueur a reellement paye,
et resterait vrai si la facturation revenait par un autre chemin.
"""

from unittest.mock import MagicMock

import pytest
from animetix.containers import container
from animetix.models import Profile
from core.domain.services.berrix_economy import FEATURE_BX_COSTS
from dependency_injector import providers
from django.urls import reverse

START_BALANCE = 100
COUT = FEATURE_BX_COSTS["vs_battle"]


def _joueur(django_user_model, nom, solde=START_BALANCE):
    user = django_user_model.objects.create_user(nom, password="x")
    Profile.objects.update_or_create(user=user, defaults={"wallet_balance": solde})
    return user


def _solde(user):
    return Profile.objects.get(user=user).wallet_balance


def _combat_rendu():
    """Un resultat qui se serialise comme le vrai : la vue appelle `model_dump()`
    sur les deux personnages et sur chaque tour du debat."""
    perso = MagicMock()
    perso.model_dump.return_value = {"name": "Goku"}
    tour = MagicMock()
    tour.model_dump.return_value = {"speaker": "Goku", "text": "..."}
    resultat = MagicMock()
    resultat.character_a = perso
    resultat.character_b = perso
    resultat.winner = "Goku"
    resultat.verdict_summary = "Goku l'emporte."
    resultat.debate_history = [tour]
    return resultat


def _usage(quota=True):
    usage = MagicMock()
    usage.check_quota.return_value = quota
    return usage


def _lance(api_client, vs_service, usage):
    with (
        container.core.vs_battle_service.override(providers.Object(vs_service)),
        container.infrastructure.usage_port.override(providers.Object(usage)),
    ):
        return api_client.post(
            reverse("api_vs_battle_run"),
            {"char_a": "Goku", "char_b": "Luffy"},
            format="json",
        )


@pytest.mark.django_db
def test_un_combat_qui_echoue_ne_debite_pas(api_client, django_user_model):
    """Le cas reel : le brain dort, `run_battle` leve, le joueur recoit un 500.

    Il ne doit pas avoir paye pour ca."""
    user = _joueur(django_user_model, "perdante")
    api_client.force_authenticate(user=user)
    vs = MagicMock()
    vs.run_battle.side_effect = RuntimeError("brain injoignable")

    reponse = _lance(api_client, vs, _usage())

    assert reponse.status_code == 500
    assert _solde(user) == START_BALANCE, (
        f"{START_BALANCE - _solde(user)} Bx preleves pour un combat qui n'a "
        "jamais eu lieu, et aucun remboursement"
    )


@pytest.mark.django_db
def test_une_entree_refusee_par_le_service_ne_debite_pas(api_client, django_user_model):
    """`ValueError` rend 400 : c'est une entree invalide, pas un service rendu."""
    user = _joueur(django_user_model, "invalide")
    api_client.force_authenticate(user=user)
    vs = MagicMock()
    vs.run_battle.side_effect = ValueError("personnage inconnu")

    reponse = _lance(api_client, vs, _usage())

    assert reponse.status_code == 400
    assert _solde(user) == START_BALANCE


@pytest.mark.django_db
def test_un_quota_atteint_refuse_avant_tout_debit(api_client, django_user_model):
    user = _joueur(django_user_model, "quota")
    api_client.force_authenticate(user=user)
    vs = MagicMock()

    reponse = _lance(api_client, vs, _usage(quota=False))

    assert reponse.status_code == 403
    assert _solde(user) == START_BALANCE
    vs.run_battle.assert_not_called()


@pytest.mark.django_db
def test_un_solde_insuffisant_refuse_AVANT_le_travail_GPU(
    api_client, django_user_model
):
    """Le controle de solde doit precéder l'appel au brain : lancer un combat
    GPU pour une requete qu'on sait impayable depense du temps de L4 pour rien."""
    user = _joueur(django_user_model, "fauchee", solde=COUT - 1)
    api_client.force_authenticate(user=user)
    vs = MagicMock()
    vs.run_battle.return_value = _combat_rendu()

    reponse = _lance(api_client, vs, _usage())

    assert reponse.status_code == 402
    assert _solde(user) == COUT - 1
    assert not vs.run_battle.called, "le GPU a tourne pour une requete impayable"


@pytest.mark.django_db
def test_un_combat_rendu_est_bien_facture(api_client, django_user_model):
    """Garde de DIRECTION : sans elle, une vue qui ne facturerait JAMAIS
    satisferait les quatre tests ci-dessus."""
    user = _joueur(django_user_model, "gagnante")
    api_client.force_authenticate(user=user)
    vs = MagicMock()
    vs.run_battle.return_value = _combat_rendu()

    reponse = _lance(api_client, vs, _usage())

    assert reponse.status_code == 200
    assert _solde(user) == START_BALANCE - COUT


# --- Appel long : le combat passe en flux sous la coupure du domaine ----------
#
# Prod 2026-10-02 : 174 s pour un combat, coupé à 100-125 s par le Worker
# Cloudflare — le joueur lisait « Erreur 524 ». Le front annonce le flux, la vue
# bat toutes les 10 s et rend son statut + son corps dans l'événement final.

STREAM = {"HTTP_ACCEPT": "text/event-stream, application/json;q=0.9"}


def _result(response):
    import json

    raw = b"".join(response).decode("utf-8")
    for block in raw.split("\n\n"):
        if block.startswith("event: result"):
            fields = dict(line.split(": ", 1) for line in block.splitlines())
            return json.loads(fields["data"])
    raise AssertionError(f"aucun événement result dans le flux : {raw[:200]!r}")


@pytest.mark.django_db(transaction=True)
def test_le_combat_passe_en_flux_et_reste_facture(api_client, django_user_model):
    user = _joueur(django_user_model, "fluviale")
    api_client.force_authenticate(user=user)
    vs = MagicMock()
    vs.run_battle.return_value = _combat_rendu()

    with (
        container.core.vs_battle_service.override(providers.Object(vs)),
        container.infrastructure.usage_port.override(providers.Object(_usage())),
    ):
        reponse = api_client.post(
            reverse("api_vs_battle_run"),
            {"char_a": "Goku", "char_b": "Luffy"},
            format="json",
            **STREAM,
        )
        assert reponse["Content-Type"].startswith("text/event-stream")
        resultat = _result(reponse)

    assert resultat["status"] == 200
    assert resultat["body"]["winner"] == "Goku"
    assert _solde(user) == START_BALANCE - COUT
