"""L'estimation de profondeur n'avait AUCUNE route — la page en appelait une.

Audit du 2026-09-10. Le bouton « EST. PROFONDEUR » du Spatial Lab postait sur
`/api/v1/spatial-lab/`, et les trois autres labos casses de cette passe avaient
un chemin simplement mal orthographie. Celui-la, non : `estimate_depth` existe
sur `Spatial3DInferencePort` et les deux adaptateurs l'implementent, mais
**aucune vue ne l'a jamais expose**. Le bouton promettait un travail que le web
ne savait pas demander.

Cette route est donc neuve, et elle suit les deux conventions du depot :

- `ensure_berrix` d'abord (une lecture, aucune ecriture), `deduct_berrix` une
  fois la carte produite — sinon une panne du brain, qui dort par defaut,
  facturerait le plein tarif pour un 500 ;
- on mesure le SOLDE, pas un `deduct_berrix` patche : le portefeuille dit ce que
  l'utilisateur a reellement paye.

Le moteur est remplace au niveau de `inference.inference_engine` et non du
service : le vrai `SpatialComputingService` reste dans la boucle, donc un
defaut de cablage entre la vue et lui ferait tomber ces tests au lieu de se
cacher derriere un service entierement simule.
"""

from unittest.mock import MagicMock

import pytest
from animetix.containers import get_container
from animetix.models import Profile
from core.domain.exceptions import InferenceError
from core.domain.services.berrix_economy import FEATURE_BX_COSTS
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

COUT = FEATURE_BX_COSTS["depth_estimation"]
SOLDE_INITIAL = COUT * 3

# Un PNG 1x1 : le moteur est simule, mais ce qui transite reste une vraie image.
PNG_MINIMAL = bytes.fromhex(
    "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4"
    "890000000a49444154789c6300010000050001"
)


@pytest.fixture
def cartographe(django_user_model):
    user = django_user_model.objects.create_user("cartographe", password="x")
    Profile.objects.update_or_create(
        user=user, defaults={"wallet_balance": SOLDE_INITIAL}
    )
    return user


@pytest.fixture
def moteur():
    """Remplace le moteur d'inference, en laissant le vrai service au milieu.

    `spatial_computing_service` est un `Singleton` : s'il a deja ete construit,
    il porte le VRAI moteur et l'override passe inapercu — le test verifierait
    alors une vue qui parle a un moteur qu'il ne controle pas. D'ou le
    `.reset()` de part et d'autre, qui force sa reconstruction.
    """
    faux = MagicMock()
    conteneur = get_container()
    conteneur.inference.inference_engine.override(faux)
    conteneur.core.spatial_computing_service.reset()
    try:
        yield faux
    finally:
        conteneur.inference.inference_engine.reset_last_overriding()
        conteneur.core.spatial_computing_service.reset()


def _solde(user):
    return Profile.objects.get(user=user).wallet_balance


def _image():
    return SimpleUploadedFile("affiche.png", PNG_MINIMAL, content_type="image/png")


def _demander(api_client, user, **donnees):
    api_client.force_authenticate(user=user)
    return api_client.post(reverse("api_spatial_depth"), donnees, format="multipart")


@pytest.mark.django_db
def test_une_carte_de_profondeur_est_rendue_en_data_uri(
    api_client, cartographe, moteur
):
    moteur.estimate_depth.return_value = PNG_MINIMAL

    reponse = _demander(api_client, cartographe, image=_image())

    assert reponse.status_code == 200
    assert reponse.data["status"] == "success"
    # La page fait `<img src={depthResult.depth_map}>` : une data-URI, donc,
    # et pas des octets bruts qu'aucun navigateur n'afficherait.
    assert reponse.data["depth_map"].startswith("data:image/png;base64,")
    assert _solde(cartographe) == SOLDE_INITIAL - COUT


@pytest.mark.django_db
def test_l_image_transmise_est_bien_celle_qui_est_analysee(
    api_client, cartographe, moteur
):
    """Sans quoi la vue pourrait rendre une carte sans jamais lire le fichier."""
    moteur.estimate_depth.return_value = PNG_MINIMAL

    _demander(api_client, cartographe, image=_image())

    moteur.estimate_depth.assert_called_once()
    assert moteur.estimate_depth.call_args.args[0] == PNG_MINIMAL


@pytest.mark.django_db
def test_sans_image_rien_n_est_facture(api_client, cartographe, moteur):
    reponse = _demander(api_client, cartographe)

    assert reponse.status_code == 400
    assert _solde(cartographe) == SOLDE_INITIAL
    moteur.estimate_depth.assert_not_called()


@pytest.mark.django_db
def test_un_solde_insuffisant_est_refuse_avant_le_gpu(api_client, cartographe, moteur):
    """`ensure_berrix` refuse tot : on ne reveille pas le L4 pour rien."""
    Profile.objects.filter(user=cartographe).update(wallet_balance=0)

    reponse = _demander(api_client, cartographe, image=_image())

    assert reponse.status_code == 402
    moteur.estimate_depth.assert_not_called()


@pytest.mark.django_db
def test_une_panne_du_moteur_ne_se_facture_pas(api_client, cartographe, moteur):
    moteur.estimate_depth.side_effect = InferenceError("brain endormi")

    reponse = _demander(api_client, cartographe, image=_image())

    assert reponse.status_code == 503
    assert _solde(cartographe) == SOLDE_INITIAL
    # `apiClient` toaste `message` en priorite, et `error` a defaut. Sans un
    # `message` lisible ici, l'ecran afficherait la cle technique
    # « depth_unavailable » -- exactement le defaut que `MangaLabPage` a du
    # corriger a la main cote page.
    assert reponse.data["message"] and " " in reponse.data["message"]
