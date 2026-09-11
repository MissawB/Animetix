"""Réveil de la VM Suwayomi depuis les vues.

Ces tests surchargent des fournisseurs NOMMÉS (`suwayomi_lifecycle`,
`suwayomi_adapter`), jamais le conteneur entier : un `MagicMock()` posé sur un
conteneur répond à n'importe quel nom de méthode et laisserait passer une
erreur de câblage.

Attention au SUPPORT de la surcharge, il n'est pas le même pour les deux :
`suwayomi_lifecycle` est consommé par un appel direct `Container.xxx()` dans
`suwayomi.py:_lifecycle()`, donc sur la CLASSE ; `suwayomi_adapter` arrive par
`@inject`, donc sur l'INSTANCE `get_container()`.
"""

from unittest.mock import MagicMock

import pytest
from adapters.persistence.suwayomi_adapter import SuwayomiUnavailableError
from animetix.containers import Container, get_container
from core.ports.compute_lifecycle_port import ComputeLifecyclePort, WakeState
from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework.test import APIClient


class SpyLifecycle(ComputeLifecyclePort):
    """Compte les réveils. `ensure_awake_calls` est ce qui prouve qu'un visiteur
    anonyme ne déclenche AUCUN démarrage — l'assertion centrale de ce fichier."""

    def __init__(self, state=WakeState.ASLEEP, awake_state=WakeState.STARTING):
        self.state = state
        # Verdict rendu par le reveil. Distinct de `state`, qui est l'etat VU
        # sans effet de bord : une machine eteinte peut tres bien ne pas
        # pouvoir demarrer, et c'est justement le cas qui nous occupe.
        self.awake_state = awake_state
        self.peek_calls = 0
        self.ensure_awake_calls = 0

    def peek(self):
        self.peek_calls += 1
        return self.state

    def ensure_awake(self):
        self.ensure_awake_calls += 1
        return self.awake_state


# `reset_last_overriding()` et NON `reset_override()` : ce dernier vide toute
# la pile de surcharges et detache les liaisons de sous-conteneur, ce qui casse
# les tests SUIVANTS de facon dependante de l'ordre — et seulement en CI.
# Garde : `tests/test_di_hygiene.py`.
@pytest.fixture
def lifecycle():
    spy = SpyLifecycle()
    Container.persistence.suwayomi_lifecycle.override(spy)
    yield spy
    Container.persistence.suwayomi_lifecycle.reset_last_overriding()
    Container.persistence.suwayomi_lifecycle.reset()


@pytest.fixture
def dead_adapter():
    """Suwayomi injoignable : c'est la condition qui déclenche tout le chemin.

    Sur l'INSTANCE `get_container()` et non sur la classe `Container` : la vue
    reçoit son adaptateur par `@inject`/`Provide[...]`, qui résout depuis
    l'instance câblée dans `AnimetixConfig.ready()`. `Container()` copie ses
    providers à l'instanciation, donc surcharger la classe est un NO-OP — la
    vue partait alors en appel réseau réel, et ne « passait » que parce que
    rien n'écoute sur le port. Même règle que
    `tests/api/test_source_bindings_views.py`.

    DEPUIS b1576a46, doubler l'adaptateur NE SUFFIT PLUS. `SuwayomiSourcesView`
    sert le MIROIR local (`extension_catalog_service`) et ne retombe sur
    Suwayomi que si ce miroir est vide. Sans doubler le catalogue, la vue
    servait le miroir et repondait 200 avec une liste : les cinq tests de ce
    fichier echouaient sur `assert 200 == 503` et sur `res.json()["state"]`
    applique a une liste. Le CONTRAT teste, lui, n'a pas bouge d'une ligne --
    `suwayomi_unreachable_response` rend toujours le meme 503, le meme `state`
    et le meme `Retry-After`. C'est le chemin pour l'atteindre qui a change,
    et c'est donc la seule chose que ce correctif deplace. Meme patron que
    3a0fd0fe, qui a recable les trois tests voisins.
    """
    fake = MagicMock()
    fake.get_sources.side_effect = SuwayomiUnavailableError("connection refused")
    provider = get_container().persistence.suwayomi_adapter
    provider.override(fake)

    catalogue = MagicMock()
    # Miroir VIDE : c'est la seule condition sous laquelle la vue interroge
    # encore Suwayomi -- donc la seule qui mene au chemin de repli teste ici.
    catalogue.last_synced.return_value = None
    catalogue.refresh.side_effect = SuwayomiUnavailableError("connection refused")
    catalogue_provider = get_container().core.extension_catalog_service
    catalogue_provider.override(catalogue)

    yield fake

    catalogue_provider.reset_last_overriding()
    catalogue_provider.reset()
    provider.reset_last_overriding()
    provider.reset()


@pytest.fixture
def staff_client(db):
    user = get_user_model().objects.create_user(
        username="proprio", password="x", is_staff=True
    )
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.mark.django_db
def test_un_anonyme_ne_reveille_jamais_la_machine(lifecycle, dead_adapter):
    """Un visiteur anonyme qui peut allumer une VM, c'est un levier de coût
    offert à n'importe qui. Ce test rougit si quelqu'un « simplifie » en
    appelant ensure_awake sans regarder l'utilisateur."""
    res = APIClient().get(reverse("api_suwayomi_sources"))

    assert res.status_code == 503
    assert lifecycle.ensure_awake_calls == 0
    assert res.json()["state"] == "asleep"


@pytest.mark.django_db
def test_un_compte_connecte_reveille_la_machine(lifecycle, dead_adapter, staff_client):
    res = staff_client.get(reverse("api_suwayomi_sources"))

    assert res.status_code == 503
    assert lifecycle.ensure_awake_calls == 1
    assert res.json()["state"] == "starting"


@pytest.mark.django_db
def test_l_etat_starting_porte_un_retry_after(lifecycle, dead_adapter, staff_client):
    """Sans cet en-tête le client ne sait pas quand repasser, et soit il
    martèle, soit il abandonne."""
    res = staff_client.get(reverse("api_suwayomi_sources"))

    assert res["Retry-After"] == "15"


@pytest.mark.django_db
def test_une_machine_debout_mais_muette_est_une_panne_pour_un_anonyme(
    lifecycle, dead_adapter
):
    """`peek` rend RUNNING : la machine tourne, donc son silence n'est pas une
    veille. Annoncer `asleep` inviterait à se connecter pour rien."""
    lifecycle.state = WakeState.RUNNING

    res = APIClient().get(reverse("api_suwayomi_sources"))

    assert res.json()["state"] == "unreachable"
    assert not res.has_header("Retry-After")


@pytest.mark.django_db
def test_la_forme_historique_du_503_est_preservee(lifecycle, dead_adapter):
    """Les clients existants ne lisent que `error` et `message`. Casser cette
    forme casserait le front déployé avant que le nouveau ne soit livré."""
    res = APIClient().get(reverse("api_suwayomi_sources"))
    body = res.json()

    assert body["error"] == "suwayomi_unreachable"
    assert isinstance(body["message"], str) and body["message"]


@pytest.mark.django_db
def test_la_penurie_de_capacite_a_son_propre_message(
    lifecycle, dead_adapter, staff_client
):
    """« Le serveur demarre » serait un mensonge : rien ne demarre, et rien ne
    redemarrera tant que la zone n'aura pas libere de la capacite. Mesure du
    2026-09-11 : le front a affiche « demarrage en cours » pendant que Compute
    refusait trois fois de suite."""
    lifecycle.awake_state = WakeState.CAPACITY_UNAVAILABLE

    res = staff_client.get(reverse("api_suwayomi_sources"))

    body = res.json()
    assert res.status_code == 503
    assert body["state"] == "capacity_unavailable"
    assert "pas un problème de ton côté" in body["message"]


@pytest.mark.django_db
def test_la_penurie_de_capacite_ne_porte_pas_de_retry_after(
    lifecycle, dead_adapter, staff_client
):
    """Un `Retry-After` ferait repasser le client dans quinze secondes, pour se
    voir refuser a l'identique. L'attente utile se compte en minutes, et c'est
    le texte qui la porte."""
    lifecycle.awake_state = WakeState.CAPACITY_UNAVAILABLE

    res = staff_client.get(reverse("api_suwayomi_sources"))

    assert not res.has_header("Retry-After")
