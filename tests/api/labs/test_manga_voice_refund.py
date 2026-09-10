"""Un workflow qui echoue APRES avoir ete accepte doit rendre les 200 Bx.

C'est le dernier point reste ouvert du balayage de facturation du 2026-09-09.
Manga Voice facture desormais l'ACCEPTATION de la tache (`a64f2c48`) : le 202
promet que le workflow GCP est declenche et son polling en file, et c'est la
seule chose que la vue puisse garantir. Mais le travail continue ailleurs, et
il peut echouer -- `poll_workflow_view` a une branche `FAILED or CANCELLED` qui
ne faisait qu'ecrire l'echec dans le cache.

L'utilisateur avait donc paye le deuxieme prix du catalogue pour un doublage
qui n'existera jamais, et rien ne le lui rendait.

TROIS CONTRAINTES, et chacune a dicte une partie de la conception :

1. `poll_workflow_view` ne recoit que `execution_name` et `task_id`. Elle ne
   sait NI qui a paye NI combien. Il faut donc un ancrage pose au moment du
   debit et retrouvable au moment de l'echec.

2. Cet ancrage doit etre DURABLE. Le cache est Redis en production mais
   `LocMemCache` en developpement, et ce depot a deja paye le prix d'un
   stockage ephemere pris pour durable -- le journal du sentinel ecrivait dans
   un `/tmp` en RAM qui mourait a chaque scale-down. L'ancrage est donc une
   ligne `WalletTransaction` en base, dont la description porte le `task_id`.

3. Le remboursement doit avoir lieu AU PLUS UNE FOIS. Cloud Tasks reessaie, et
   `poll_workflow_view` est appelable deux fois avec le meme `task_id` : un
   double credit fabriquerait des Bx. L'idempotence se lit sur la meme table --
   un credit existant pour ce `task_id` bloque le suivant.

On mesure le SOLDE, pas un helper patche : meme regle que
`test_akinetix_rl_honesty` et `test_manga_voice_billing`.
"""

import json
from unittest.mock import patch

import pytest
from animetix.models import Profile, WalletTransaction
from core.domain.services.berrix_economy import FEATURE_BX_COSTS
from django.urls import reverse

COUT = FEATURE_BX_COSTS["manga_voice"]
SOLDE_INITIAL = COUT * 3


@pytest.fixture
def joueur(django_user_model):
    user = django_user_model.objects.create_user("doubleur", password="x")
    Profile.objects.update_or_create(
        user=user, defaults={"wallet_balance": SOLDE_INITIAL}
    )
    return user


def _solde(user):
    return Profile.objects.get(user=user).wallet_balance


def _lancer_et_payer(api_client, joueur, settings):
    """Passe par la VRAIE vue : c'est elle qui pose l'ancrage du remboursement.

    Fabriquer la ligne de debit a la main testerait ma propre fixture ; ici, si
    la vue cesse d'inscrire le `task_id`, ces tests rougissent.
    """
    settings.IS_PRODUCTION = True
    api_client.force_authenticate(user=joueur)
    with patch("animetix.api.labs.manga.GCPWorkflowsClient") as classe:
        classe.return_value.trigger_pipeline.return_value = "projects/p/exec/ex-1"
        reponse = api_client.post(
            reverse("manga-voice"),
            {
                "image": "b64_image",
                "reference_audio": "b64_audio",
                "target_lang": "French",
            },
            format="json",
        )
    assert reponse.status_code == 202
    assert (
        _solde(joueur) == SOLDE_INITIAL - COUT
    ), "le debit d'acceptation n'a pas eu lieu"
    return reponse.data["task_id"]


def _sonder(client, task_id, etat, settings, resultat=None):
    settings.IS_PRODUCTION = False  # saute la verification OIDC
    with patch("animetix.tasks_views.GCPWorkflowsClient") as classe:
        classe.return_value.get_execution_status.return_value = {
            "state": etat,
            "error": "le workflow a explose",
            "result": resultat or {},
        }
        return client.post(
            reverse("poll-workflow"),
            data=json.dumps(
                {"execution_name": "projects/p/exec/ex-1", "task_id": task_id}
            ),
            content_type="application/json",
        )


@pytest.mark.django_db
def test_un_workflow_qui_echoue_apres_acceptation_rembourse(
    api_client, client, joueur, settings
):
    task_id = _lancer_et_payer(api_client, joueur, settings)

    reponse = _sonder(client, task_id, "FAILED", settings)

    assert reponse.status_code == 200
    assert _solde(joueur) == SOLDE_INITIAL, (
        f"{SOLDE_INITIAL - _solde(joueur)} Bx retenus pour un doublage qui "
        "n'existera jamais"
    )


@pytest.mark.django_db
def test_un_workflow_annule_rembourse_aussi(api_client, client, joueur, settings):
    """`CANCELLED` tombe dans la meme branche que `FAILED` : rien n'est livre."""
    task_id = _lancer_et_payer(api_client, joueur, settings)

    _sonder(client, task_id, "CANCELLED", settings)

    assert _solde(joueur) == SOLDE_INITIAL


@pytest.mark.django_db
def test_le_remboursement_n_a_lieu_qu_une_fois(api_client, client, joueur, settings):
    """Cloud Tasks reessaie. Un second credit fabriquerait des Bx."""
    task_id = _lancer_et_payer(api_client, joueur, settings)

    _sonder(client, task_id, "FAILED", settings)
    _sonder(client, task_id, "FAILED", settings)
    _sonder(client, task_id, "FAILED", settings)

    assert _solde(joueur) == SOLDE_INITIAL, (
        f"solde {_solde(joueur)} au lieu de {SOLDE_INITIAL} : le remboursement "
        "s'est applique plusieurs fois et a cree de la monnaie"
    )
    credits = WalletTransaction.objects.filter(user=joueur, amount__gt=0)
    assert credits.count() == 1


@pytest.mark.django_db
def test_un_workflow_reussi_ne_rembourse_pas(api_client, client, joueur, settings):
    """Garde de DIRECTION : sans elle, un remboursement inconditionnel
    satisferait tous les tests ci-dessus et rendrait la fonctionnalite
    gratuite."""
    task_id = _lancer_et_payer(api_client, joueur, settings)

    _sonder(
        client,
        task_id,
        "SUCCEEDED",
        settings,
        resultat={"translated_text": "Bonjour", "audio_url": "https://x/a.wav"},
    )

    assert _solde(joueur) == SOLDE_INITIAL - COUT, "un doublage livre a ete rembourse"


@pytest.mark.django_db
def test_un_workflow_encore_actif_ne_rembourse_pas(
    api_client, client, joueur, settings
):
    """`ACTIVE` rend 503 pour que Cloud Tasks repasse plus tard. Rembourser ici
    rendrait le doublage gratuit des qu'il prend du temps."""
    task_id = _lancer_et_payer(api_client, joueur, settings)

    reponse = _sonder(client, task_id, "ACTIVE", settings)

    assert reponse.status_code == 503
    assert _solde(joueur) == SOLDE_INITIAL - COUT


@pytest.mark.django_db
def test_le_remboursement_laisse_une_trace_lisible(
    api_client, client, joueur, settings
):
    """Un solde qui remonte sans explication est aussi opaque qu'un solde qui
    baisse sans explication : l'historique doit dire pourquoi."""
    task_id = _lancer_et_payer(api_client, joueur, settings)

    _sonder(client, task_id, "FAILED", settings)

    trace = WalletTransaction.objects.filter(user=joueur, amount__gt=0).get()
    assert trace.amount == COUT
    assert trace.transaction_type == "refund"
    assert task_id in trace.description


@pytest.mark.django_db
def test_un_task_id_que_personne_n_a_paye_ne_credite_rien(client, joueur, settings):
    """Le cas de securite, et il n'est pas theorique.

    Hors production, `poll_workflow_view` saute entierement la verification
    OIDC. Un `task_id` inconnu -- forge, ou celui d'un workflow qui n'a jamais
    ete facture -- ne doit creer AUCUNE monnaie.
    """
    reponse = _sonder(client, "task-inexistant-0000", "FAILED", settings)

    assert reponse.status_code == 200
    assert _solde(joueur) == SOLDE_INITIAL
    assert not WalletTransaction.objects.filter(amount__gt=0).exists()
