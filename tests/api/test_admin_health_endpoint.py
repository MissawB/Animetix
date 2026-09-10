"""`HealthPage` interrogeait un endpoint qui n'a jamais existe.

Mesure du 2026-09-10 : le front appelle `/api/v1/admin/health/` toutes les 30 s
et lit `{brain_status, cache_status, celery_status}`. Aucune de ces trois cles
n'existait au backend, ni dans le contrat OpenAPI genere -- les tuiles n'ont
jamais eu de producteur, et la page affichait `undefined` en boucle.

Trois choses ont ete decidees en ecrivant cet endpoint, et chacune vient d'un
fait mesure plutot que d'une preference :

1. LE BRAIN N'EST PAS SONDE. Une sonde ici, a 30 s d'intervalle, reveillerait le
   L4 deux fois par minute -- c'est exactement le mecanisme mesure a ~35
   demarrages par jour pour zero utilisateur, celui qui a fait couper
   l'ingestion nocturne. La tuile dit donc « non sonde » et renvoie au panneau
   qui, lui, mesure vraiment (`ClusterHealthPanel`).

2. IL N'Y A PLUS DE CELERY. `settings.py` le dit en clair -- « CELERY_BEAT_SCHEDULE
   has been decommissioned in favor of serverless Google Cloud Run Jobs » -- et
   `enqueue_task` passe par Google Cloud Tasks en production, en execution
   immediate en developpement. Une tuile « CELERY » decrit un composant PARTI :
   la dire « Online » serait faux, la dire « Offline » le serait aussi (elle
   n'est pas en panne). L'endpoint rend donc l'etat du mecanisme REEL.

3. POSTGRES ETAIT CABLE EN DUR sur `'Connected'` dans la page. Ce n'est pas
   tautologique : la page rend cote client, donc elle affichait « Connected »
   meme quand l'API etait injoignable. Le statut vient desormais du serveur, qui
   fait une vraie requete.
"""

from unittest.mock import patch

import pytest
from django.urls import reverse


@pytest.fixture
def admin(django_user_model):
    return django_user_model.objects.create_superuser("chef", "c@x.fr", "x")


@pytest.fixture
def membre(django_user_model):
    return django_user_model.objects.create_user("simple", password="x")


def _sonder(api_client, utilisateur):
    api_client.force_authenticate(user=utilisateur)
    return api_client.get(reverse("api_admin_health"))


@pytest.mark.django_db
def test_l_endpoint_rend_les_quatre_statuts_que_la_page_lit(api_client, admin):
    """Le contrat, cote a cote avec ce que `HealthPage` consomme."""
    reponse = _sonder(api_client, admin)

    assert reponse.status_code == 200
    for cle in ("db_status", "cache_status", "tasks_status", "brain_status"):
        assert (
            cle in reponse.data
        ), f"{cle} manque : la tuile correspondante resterait vide"


@pytest.mark.django_db
def test_la_base_et_le_cache_sont_reellement_mesures(api_client, admin):
    """Sur un environnement de test sain, les deux repondent."""
    reponse = _sonder(api_client, admin)

    assert reponse.data["db_status"] == "Connected"
    assert reponse.data["cache_status"] == "Online"


@pytest.mark.django_db
def test_un_cache_en_panne_est_annonce_comme_tel(api_client, admin):
    """La mesure doit MESURER : un cache injoignable ne doit pas ressortir
    « Online ». Sans ce test, un statut cable en dur passerait le precedent."""
    with patch("animetix.api.admin_api.cache") as faux_cache:
        faux_cache.set.side_effect = RuntimeError("redis injoignable")
        reponse = _sonder(api_client, admin)

    assert reponse.data["cache_status"] == "Offline"


@pytest.mark.django_db
def test_un_cache_qui_ne_rend_pas_ce_qu_on_y_a_mis_est_hors_ligne(api_client, admin):
    """Un aller-retour, pas seulement un `set` sans erreur.

    Un cache qui accepte l'ecriture et rend `None` a la lecture -- une instance
    saturee qui evince immediatement, par exemple -- est inutilisable. `set`
    silencieux + `get` vide est precisement le mode d'echec qu'un simple
    « ca n'a pas leve » laisserait passer.
    """
    with patch("animetix.api.admin_api.cache") as faux_cache:
        faux_cache.get.return_value = None
        reponse = _sonder(api_client, admin)

    assert reponse.data["cache_status"] == "Offline"


@pytest.mark.django_db
def test_le_brain_n_est_JAMAIS_sonde(api_client, admin):
    """LE test de cout, et il n'est pas theorique.

    La page rafraichit toutes les 30 s. Sonder le brain ici le reveillerait deux
    fois par minute -- ~35 demarrages L4 par jour pour zero utilisateur, la
    mesure qui a fait couper l'ingestion nocturne. Aucune requete sortante ne
    doit partir de cet endpoint.
    """
    with patch("requests.get") as get, patch("requests.post") as post:
        reponse = _sonder(api_client, admin)

    assert not get.called and not post.called, (
        "cet endpoint a emis une requete HTTP : a 30 s d'intervalle il reveille "
        "le GPU en boucle"
    )
    assert reponse.data["brain_status"] == "Non sondé"
    assert reponse.data["brain_note"], "il faut DIRE pourquoi on ne sait pas"


@pytest.mark.django_db
def test_le_statut_des_taches_nomme_le_mecanisme_reel(api_client, admin, settings):
    """Plus de Celery : `settings.py` le declare decommissionne et `enqueue_task`
    passe par Cloud Tasks. Le statut doit nommer ce qui tourne vraiment."""
    settings.IS_PRODUCTION = False
    reponse = _sonder(api_client, admin)

    assert (
        "celery" not in str(reponse.data).lower()
    ), "l'endpoint parle encore de Celery, qui est decommissionne"
    assert reponse.data["tasks_status"] == "Eager (dev)"


@pytest.mark.django_db
def test_un_non_admin_n_y_a_pas_acces(api_client, membre):
    """Ces statuts decrivent l'infrastructure : ils ne sortent pas du staff."""
    assert _sonder(api_client, membre).status_code in (401, 403)
