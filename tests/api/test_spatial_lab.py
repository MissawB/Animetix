from unittest.mock import MagicMock, patch

import pytest
from animetix.api.labs import (
    CinematicReconstructionView,
    Generate3DDataView,
    SpatialLabDataView,
)
from animetix.containers import get_container
from animetix.models import Profile, WalletTransaction
from core.domain.exceptions import InferenceError
from core.domain.services.berrix_economy import FEATURE_BX_COSTS
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import RequestFactory
from django.urls import reverse
from rest_framework.test import APIClient


@pytest.fixture
def dummy_image():
    return SimpleUploadedFile("poster.png", b"image_content", content_type="image/png")


@pytest.fixture
def dummy_video():
    return SimpleUploadedFile("clip.mp4", b"video_content", content_type="video/mp4")


def test_spatial_lab_data_view():
    factory = RequestFactory()
    request = factory.get("/api/v1/labs/spatial/")
    view = SpatialLabDataView.as_view()
    response = view(request)
    assert response.status_code == 200
    assert any(tool["id"] == "generate-3d" for tool in response.data["tools"])


def test_generate_3d_data_view(dummy_image):
    factory = RequestFactory()
    request = factory.post(
        "/api/v1/labs/spatial/generate-3d/",
        {"image": dummy_image, "title": "Test Scene"},
    )

    mock_service = MagicMock()
    mock_service.reconstruct_3d_scene.return_value = {
        "status": "success",
        "model_url": "http://storage.com/model.ply",
        "viewer_type": "gaussian_splatting",
    }
    container = get_container()
    container.core.spatial_computing_service.override(mock_service)
    try:
        with (
            patch("animetix.api.labs.spatial.deduct_berrix"),
            patch("animetix.api.labs.spatial.ensure_berrix"),
        ):
            view = Generate3DDataView.as_view(permission_classes=[])
            response = view(request)
    finally:
        container.core.spatial_computing_service.reset_last_overriding()
    assert response.status_code == 200
    assert response.data["model_url"] == "http://storage.com/model.ply"


# --- Le câblage réel du service spatial --------------------------------------
#
# `test_generate_3d_data_view` ci-dessus remplace le service ENTIER par un
# `MagicMock`, qui répond à `reconstruct_3d_scene` quoi qu'il arrive. Il ne peut
# donc rien dire de la classe que le conteneur sert vraiment. Ici on ne mocke
# que le moteur d'inférence, donc le vrai `SpatialComputingService` est
# instancié et exécuté.


@pytest.fixture
def mock_spatial_engine():
    engine = MagicMock()
    container = get_container()
    with container.inference.inference_engine.override(engine):
        container.core.spatial_computing_service.reset()
        yield engine
    container.core.spatial_computing_service.reset()


def test_the_wired_spatial_service_reaches_the_depth_estimator(mock_spatial_engine):
    """`reconstruct_3d_scene` appelle `estimate_depth` puis `generate_3d_scene`
    sur ce qu'on lui injecte. Le conteneur lui passait `vision_service`
    (`AdvancedVisionService`), qui n'a ni l'une ni l'autre ni de `__getattr__` :
    AttributeError garanti sur la vue comme sur `generate_3d_scene_task`.
    """
    mock_spatial_engine.estimate_depth.return_value = b"depth_map"
    mock_spatial_engine.generate_3d_scene.return_value = {
        "status": "success",
        "model_url": "http://storage.com/model.ply",
        "point_count": 42,
    }
    service = get_container().core.spatial_computing_service()

    result = service.reconstruct_3d_scene(b"image_bytes", "Test Scene")

    assert result["status"] == "success"
    assert result["model_url"] == "http://storage.com/model.ply"
    mock_spatial_engine.estimate_depth.assert_called_once()
    mock_spatial_engine.generate_3d_scene.assert_called_once()


def test_the_wired_cinematic_service_got_the_inference_port(mock_spatial_engine):
    """Même défaut, quatrième occurrence. `reconstruct_dynamic_cinematic_scene`
    appelle `estimate_depth` / `generate_3d_scene` sur `self.inference_engine`,
    que le constructeur résout en `inference_engine or vision_service` — et le
    conteneur ne passait QUE `vision_service`. Ce `or` permissif est ce qui a
    masqué l'erreur : aucun `TypeError` à la construction, la panne n'arrive
    qu'au premier appel, au fond du décodage vidéo.

    On assert l'identité, pas `hasattr` : un `MagicMock` a tous les attributs,
    donc `hasattr(..., "estimate_depth")` passerait aussi sur le câblage cassé.
    """
    container = get_container()
    container.core.cinematic_volumetric_reconstruction_service.reset()
    try:
        service = container.core.cinematic_volumetric_reconstruction_service()
        assert service.inference_engine is mock_spatial_engine
    finally:
        container.core.cinematic_volumetric_reconstruction_service.reset()


# --- Les Berrix du labo spatial : contrôle avant, débit après ----------------
#
# 150 Bx et 500 Bx, les deux plus gros tarifs du catalogue, étaient débités
# avant le travail. Non observable jusqu'ici : ces deux vues levaient de toute
# façon (`AttributeError`), donc elles facturaient *systématiquement* pour
# rendre 500.


@pytest.fixture
def rich_client(db):
    client = APIClient()
    user = User.objects.create_user(username="sculptor", password="pw")
    Profile.objects.filter(user=user).update(wallet_balance=1000)
    client.force_authenticate(user=user)
    return client, user


@pytest.mark.django_db
def test_a_failed_3d_reconstruction_costs_nothing(
    rich_client, mock_spatial_engine, dummy_image
):
    client, user = rich_client
    mock_spatial_engine.estimate_depth.side_effect = InferenceError(
        "Aucun moteur d'inférence n'a servi estimate_depth"
    )

    res = client.post(
        reverse("api_generate_3d"),
        {"image": dummy_image, "title": "Poster"},
        format="multipart",
    )

    # 503 typé, plus un 500 muet (prod, 2026-09-18 : la page disait « erreur
    # interne » pour un moteur qui se réveillait ou manquait).
    assert res.status_code == 503
    assert res.data["error"] == "spatial_unavailable"
    assert Profile.objects.get(user=user).wallet_balance == 1000
    assert WalletTransaction.objects.filter(user=user).count() == 0


@pytest.mark.django_db
def test_a_3d_reconstruction_that_reports_an_error_costs_nothing(
    rich_client, mock_spatial_engine, dummy_image
):
    """Cas distinct du précédent : `reconstruct_3d_scene` n'est pas obligée de
    lever, elle peut rendre `{"status": "error"}`. La vue rendait alors HTTP 200
    et facturait quand même 150 Bx pour un modèle 3D inexistant.
    """
    mock_spatial_engine.estimate_depth.return_value = b""

    client, user = rich_client
    res = client.post(
        reverse("api_generate_3d"),
        {"image": dummy_image, "title": "Poster"},
        format="multipart",
    )

    # Le service avale l'échec et rend `{"status": "error"}` : la vue en fait
    # un 503 avec le message (avant : 200, et la page cherchait une scène).
    assert res.status_code == 503
    assert res.json()["error"] == "spatial_unavailable"
    assert res.json()["message"]
    assert Profile.objects.get(user=user).wallet_balance == 1000
    assert WalletTransaction.objects.filter(user=user).count() == 0


@pytest.mark.django_db
def test_a_successful_3d_reconstruction_is_charged_once(
    rich_client, mock_spatial_engine, dummy_image
):
    client, user = rich_client
    mock_spatial_engine.estimate_depth.return_value = b"depth_map"
    mock_spatial_engine.generate_3d_scene.return_value = {
        "status": "success",
        "model_url": "http://storage.com/model.ply",
        "point_count": 42,
    }

    res = client.post(
        reverse("api_generate_3d"),
        {"image": dummy_image, "title": "Poster"},
        format="multipart",
    )

    assert res.status_code == 200
    assert (
        Profile.objects.get(user=user).wallet_balance
        == 1000 - FEATURE_BX_COSTS["image_to_3d"]
    )
    assert WalletTransaction.objects.filter(user=user).count() == 1


@pytest.mark.django_db
def test_a_zero_balance_never_reaches_the_3d_engine(
    rich_client, mock_spatial_engine, dummy_image
):
    client, user = rich_client
    Profile.objects.filter(user=user).update(wallet_balance=0)

    res = client.post(
        reverse("api_generate_3d"),
        {"image": dummy_image, "title": "Poster"},
        format="multipart",
    )

    assert res.status_code == 402
    mock_spatial_engine.estimate_depth.assert_not_called()


@pytest.mark.django_db
def test_a_failed_cinematic_reconstruction_costs_nothing(rich_client, dummy_video):
    """Le pipeline vidéo (imageio + PIL) n'est pas pilotable depuis un test ;
    ici c'est la facturation de la vue qui est sous test, pas le câblage — ce
    dernier a son propre test d'identité plus haut.
    """
    client, user = rich_client
    mock_service = MagicMock()
    mock_service.reconstruct_dynamic_cinematic_scene.side_effect = InferenceError(
        "Aucun moteur d'inférence n'a servi estimate_depth"
    )
    container = get_container()
    container.core.cinematic_volumetric_reconstruction_service.override(mock_service)
    try:
        res = client.post(
            reverse("api_cinematic_reconstruction"),
            {"video": dummy_video, "title": "Clip"},
            format="multipart",
        )
    finally:
        container.core.cinematic_volumetric_reconstruction_service.reset_last_overriding()

    # 503 typé, plus un 500 muet (prod, 2026-09-18 : la page disait « erreur
    # interne » pour un moteur qui se réveillait ou manquait).
    assert res.status_code == 503
    assert res.data["error"] == "cinematic_unavailable"
    assert Profile.objects.get(user=user).wallet_balance == 1000
    assert WalletTransaction.objects.filter(user=user).count() == 0


def test_cinematic_reconstruction_view(dummy_video):
    factory = RequestFactory()
    request = factory.post("/api/v1/labs/spatial/cinematic/", {"video": dummy_video})

    mock_service = MagicMock()
    mock_service.reconstruct_dynamic_cinematic_scene.return_value = {
        "status": "success",
        "frames": [{"timestamp": 0, "model_url": "url"}],
    }
    container = get_container()
    container.core.cinematic_volumetric_reconstruction_service.override(mock_service)
    try:
        with (
            patch("animetix.api.labs.spatial.deduct_berrix"),
            patch("animetix.api.labs.spatial.ensure_berrix"),
        ):
            view = CinematicReconstructionView.as_view(permission_classes=[])
            response = view(request)
    finally:
        container.core.cinematic_volumetric_reconstruction_service.reset_last_overriding()
    assert response.status_code == 200
    assert len(response.data["frames"]) > 0
