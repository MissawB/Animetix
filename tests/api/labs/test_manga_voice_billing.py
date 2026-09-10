"""Manga Voice prelevait 200 Bx avant d'avoir declenche quoi que ce soit.

Dernier des neuf sites du balayage du 2026-09-09, et le seul qui restait ouvert
parce que la vue est ASYNCHRONE : elle rend un `task_id` en 202 et le travail se
poursuit dans un workflow GCP. « Le service est rendu » n'y a donc pas de point
evident.

En lisant les trois branches, deux ne demandaient AUCUNE decision :

- la branche `except` : `trigger_pipeline` echoue, **rien n'est declenche**, la
  vue rend 500 -- et les 200 Bx sont deja partis. C'est exactement le defaut des
  huit autres routes ;
- la branche de developpement local : elle facture **200 Bx** pour une chaine
  codee en dur, « [Local Dev Fallback] Traduction simulee. », et une URL audio
  qui n'existe pas. C'est le defaut d'`akinetix_rl` a l'identique -- faire payer
  ce qui n'est pas fourni. La branche est choisie par `settings.IS_PRODUCTION`,
  donc tout deploiement ou ce drapeau est faux facturerait la simulation.

Ne reste donc ouverte que la question du REMBOURSEMENT quand le workflow echoue
APRES avoir ete accepte -- celle-la demande un chemin de credit dans le rappel de
polling, qui n'existe pas, et une decision de politique.

Comme pour `test_akinetix_rl_honesty`, on mesure le SOLDE et non un
`deduct_berrix` patche : le portefeuille dit ce que l'utilisateur a reellement
paye, et resterait vrai si la facturation revenait par un autre chemin.
"""

from unittest.mock import patch

import pytest
from animetix.models import Profile
from core.domain.services.berrix_economy import FEATURE_BX_COSTS
from django.urls import reverse

COUT = FEATURE_BX_COSTS["manga_voice"]
SOLDE_INITIAL = COUT * 3


@pytest.fixture
def joueur(django_user_model):
    user = django_user_model.objects.create_user("doubleuse", password="x")
    Profile.objects.update_or_create(
        user=user, defaults={"wallet_balance": SOLDE_INITIAL}
    )
    return user


def _solde(user):
    return Profile.objects.get(user=user).wallet_balance


def _charge():
    return {
        "image": "b64_image_content",
        "reference_audio": "b64_audio_content",
        "target_lang": "French",
    }


def _poster(api_client, joueur):
    api_client.force_authenticate(user=joueur)
    return api_client.post(reverse("manga-voice"), _charge(), format="json")


@pytest.mark.django_db
def test_un_workflow_qui_ne_demarre_pas_ne_se_facture_pas(api_client, joueur, settings):
    """La branche `except` : rien n'a ete declenche, donc rien n'est du."""
    settings.IS_PRODUCTION = True

    with patch("animetix.api.labs.manga.GCPWorkflowsClient") as classe:
        classe.return_value.trigger_pipeline.side_effect = RuntimeError("GCP refuse")
        reponse = _poster(api_client, joueur)

    assert reponse.status_code == 500
    assert _solde(joueur) == SOLDE_INITIAL, (
        f"{SOLDE_INITIAL - _solde(joueur)} Bx preleves alors que le workflow "
        "n'a meme pas demarre"
    )


@pytest.mark.django_db
def test_une_tache_de_polling_non_mise_en_file_ne_se_facture_pas(
    api_client, joueur, settings
):
    """Le workflow tourne mais personne ne viendra lire son resultat.

    Sans la tache de polling, le cache reste sur `pending` pour toujours : du
    point de vue de l'utilisateur, rien n'est livre. Ce cas est DANS le meme
    `try` que le declenchement, et il ne doit pas etre facture non plus.
    """
    settings.IS_PRODUCTION = True

    with patch("animetix.api.labs.manga.GCPWorkflowsClient") as classe:
        client = classe.return_value
        client.trigger_pipeline.return_value = "projects/p/executions/ex-1"
        client.enqueue_polling_task.side_effect = RuntimeError("file indisponible")
        reponse = _poster(api_client, joueur)

    assert reponse.status_code == 500
    assert _solde(joueur) == SOLDE_INITIAL


@pytest.mark.django_db
def test_le_repli_de_developpement_ne_facture_rien(api_client, joueur, settings):
    """200 Bx pour « [Local Dev Fallback] Traduction simulee. ».

    Meme faute qu'`akinetix_rl`, qui prelevait 12 Bx pour le moteur CPU que le
    mode classique donne gratuitement : on ne facture pas ce qu'on ne fournit
    pas. La branche etant choisie par `settings.IS_PRODUCTION`, tout
    deploiement ou ce drapeau est faux facturerait la simulation.
    """
    settings.IS_PRODUCTION = False

    reponse = _poster(api_client, joueur)

    assert reponse.status_code == 202
    assert (
        _solde(joueur) == SOLDE_INITIAL
    ), "la simulation locale a ete facturee : rien n'a ete doublé"


@pytest.mark.django_db
def test_un_workflow_accepte_est_bien_facture(api_client, joueur, settings):
    """Garde de DIRECTION : sans elle, une vue qui ne facturerait JAMAIS
    satisferait les trois tests ci-dessus."""
    settings.IS_PRODUCTION = True

    with patch("animetix.api.labs.manga.GCPWorkflowsClient") as classe:
        client = classe.return_value
        client.trigger_pipeline.return_value = "projects/p/executions/ex-1"
        reponse = _poster(api_client, joueur)

    assert reponse.status_code == 202
    assert "task_id" in reponse.data
    assert _solde(joueur) == SOLDE_INITIAL - COUT


@pytest.mark.django_db
def test_un_solde_insuffisant_refuse_avant_de_declencher_le_workflow(
    api_client, joueur, settings
):
    """Declencher une orchestration GCP pour une requete qu'on sait impayable
    depense du calcul pour rien -- et le prix est le plus eleve du catalogue
    apres le transfert de style video."""
    settings.IS_PRODUCTION = True
    Profile.objects.filter(user=joueur).update(wallet_balance=COUT - 1)

    with patch("animetix.api.labs.manga.GCPWorkflowsClient") as classe:
        client = classe.return_value
        client.trigger_pipeline.return_value = "projects/p/executions/ex-1"
        reponse = _poster(api_client, joueur)

    assert reponse.status_code == 402
    assert _solde(joueur) == COUT - 1
    assert (
        not client.trigger_pipeline.called
    ), "le workflow GCP a ete declenche pour une requete impayable"
