"""La carte de pelerinage donnait des identifiants qui changent, et tombait en
entier sur une seule fiche malformee.

`SeichijunreiMapView` (`/api/v1/explore/seichijunrei/`, `AllowAny`) etait
couverte par rien -- 40 % au releve du 2026-09-09, les lignes 36-69.

DEUX DEFAUTS, et le premier est prouve par execution :

1. L'`id` de chaque lieu etait
   `f"{item.external_id}_{hash(loc.get('location_name', ''))}"`. Or `hash()`
   sur une chaine est RANDOMISE PAR PROCESSUS en Python (PYTHONHASHSEED). Deux
   executions donnent :

       meme processus  : 5120472437291984432
       autre processus : 8030876240418089439

   L'identifiant change donc a chaque redemarrage, et deux instances Cloud Run
   servent des identifiants DIFFERENTS pour le meme lieu. Le front s'en sert
   comme cle React (`key={selectedLoc.id}`) ; rien de durable -- un lien
   partage, un favori, un signet -- ne peut s'y accrocher.

2. Le corps de la boucle appelle `loc.get(...)` sans verifier que `loc` est un
   dictionnaire. Une seule entree malformee dans `metadata` -- une chaine au
   lieu d'un objet -- leve `AttributeError`, l'`except` global attrape, et
   TOUTE la carte rend 500. Une fiche abimee eteint la carte de tout le monde.

Ces tests passent par la vraie route et mesurent la reponse servie.
"""

import builtins

import pytest
from animetix.models import MediaItem
from django.urls import reverse


def _fiche(titre, lieux, external_id="anilist-1"):
    return MediaItem.objects.create(
        external_id=external_id,
        media_type="Anime",
        title=titre,
        metadata={"real_locations_pilgrimage": lieux},
    )


LIEU = {
    "location_name": "Carrefour de Shibuya",
    "city": "Tokyo",
    "lat": 35.6595,
    "lng": 139.7005,
    "scene_description": "La scene du croisement.",
}


@pytest.mark.django_db
def test_l_identifiant_d_un_lieu_ne_depend_pas_de_hash(api_client, monkeypatch):
    """La mesure DIRECTE de l'instabilite, en processus.

    `hash` est un builtin : sa resolution est dynamique, donc le remplacer
    change ce que le module obtient -- exactement ce que fait un redemarrage
    avec une autre graine. On appelle deux fois avec deux valeurs differentes
    et on exige le MEME identifiant.
    """
    _fiche("Your Name", [LIEU])
    url = reverse("api_seichijunrei")

    monkeypatch.setattr(builtins, "hash", lambda _: 111111)
    premier = api_client.get(url).data[0]["id"]

    monkeypatch.setattr(builtins, "hash", lambda _: 999999)
    second = api_client.get(url).data[0]["id"]

    assert premier == second, (
        f"l'identifiant a change de {premier!r} a {second!r} sans qu'aucune "
        "donnee ne bouge : il n'identifie rien de durable"
    )


@pytest.mark.django_db
def test_l_identifiant_reste_lisible_et_distingue_deux_lieux(api_client):
    """Un identifiant stable ne suffit pas : il doit encore DISTINGUER.

    Garde de direction sur le correctif -- une constante serait parfaitement
    stable et parfaitement inutile.
    """
    autre = dict(LIEU, location_name="Lac Suwa", city="Nagano")
    _fiche("Your Name", [LIEU, autre])

    ids = [lieu["id"] for lieu in api_client.get(reverse("api_seichijunrei")).data]

    assert len(set(ids)) == 2, f"deux lieux distincts partagent un identifiant : {ids}"
    assert all(
        "anilist-1" in i for i in ids
    ), "l'identifiant doit rester rattachable a son media pour etre diagnosticable"


@pytest.mark.django_db
def test_une_entree_malformee_n_eteint_pas_la_carte_entiere(api_client):
    """Le cas qui compte : une fiche abimee ne doit pas priver tout le monde de
    la carte."""
    _fiche(
        "Your Name",
        ["une chaine au lieu d'un objet", LIEU, None, 42],
        external_id="anilist-1",
    )

    reponse = api_client.get(reverse("api_seichijunrei"))

    assert reponse.status_code == 200, (
        f"une seule entree malformee a rendu {reponse.status_code} : la carte "
        "est eteinte pour tous les medias"
    )
    assert len(reponse.data) == 1
    assert reponse.data[0]["location_name"] == "Carrefour de Shibuya"


@pytest.mark.django_db
def test_les_fiches_saines_survivent_a_une_fiche_abimee(api_client):
    """Meme exigence, mais entre MEDIAS : le lieu d'une autre oeuvre doit
    ressortir meme si la premiere fiche est illisible."""
    _fiche("Oeuvre abimee", "pas une liste du tout", external_id="anilist-9")
    _fiche("Your Name", [LIEU], external_id="anilist-1")

    reponse = api_client.get(reverse("api_seichijunrei"))

    assert reponse.status_code == 200
    assert [lieu["media_title"] for lieu in reponse.data] == ["Your Name"]


@pytest.mark.django_db
def test_un_lieu_bien_forme_est_servi_en_entier(api_client):
    """Garde de DIRECTION : sans elle, une vue qui filtrerait TOUT satisferait
    les tests de robustesse ci-dessus en ne servant jamais rien."""
    _fiche("Your Name", [LIEU])

    lieu = api_client.get(reverse("api_seichijunrei")).data[0]

    assert lieu["location_name"] == "Carrefour de Shibuya"
    assert lieu["city"] == "Tokyo"
    assert lieu["lat"] == 35.6595 and lieu["lng"] == 139.7005
    assert lieu["description"] == "La scene du croisement."
    assert lieu["media_title"] == "Your Name"
