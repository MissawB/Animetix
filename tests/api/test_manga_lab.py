import base64
from unittest.mock import MagicMock, patch

import pytest
from animetix.api.labs import MangaCleanLabView, MangaTranslateLabView
from animetix.containers import get_container
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import RequestFactory
from rest_framework.test import force_authenticate


@pytest.fixture
def dummy_image():
    return SimpleUploadedFile(
        "test_manga.png", b"file_content", content_type="image/png"
    )


@pytest.mark.django_db
def test_manga_clean_lab_view(dummy_image):
    factory = RequestFactory()
    user = User.objects.create_user(username="testuser")
    request = factory.post("/api/v1/manga-lab/clean/", {"image": dummy_image})
    force_authenticate(request, user=user)

    mock_primary = MagicMock()
    # Mock returns bytes
    mock_primary.inpaint_text_bubbles.return_value = b"cleaned_image_bytes"
    # The view gets the engine injected from Container.inference.inference_engine.
    container = get_container()
    container.inference.inference_engine.override(mock_primary)
    try:
        with patch("animetix.api.labs.manga.deduct_berrix"):
            view = MangaCleanLabView.as_view()
            response = view(request)
    finally:
        container.inference.inference_engine.reset_last_overriding()

    assert response.status_code == 200
    assert response.data["status"] == "success"
    assert response.data["image"] == base64.b64encode(b"cleaned_image_bytes").decode(
        "utf-8"
    )
    mock_primary.inpaint_text_bubbles.assert_called_once_with(b"file_content", [])


@pytest.mark.django_db
def test_manga_translate_lab_view(dummy_image):
    factory = RequestFactory()
    user = User.objects.create_user(username="testuser2")
    request = factory.post(
        "/api/v1/manga-lab/translate/", {"image": dummy_image, "target_lang": "English"}
    )
    force_authenticate(request, user=user)

    mock_service = MagicMock()
    mock_service.translate_manga_page.return_value = b"translated_image_bytes"
    container = get_container()
    container.core.manga_flow_service.override(mock_service)
    try:
        view = MangaTranslateLabView.as_view()
        response = view(request)
    finally:
        container.core.manga_flow_service.reset_last_overriding()

    assert response.status_code == 200
    assert response.data["status"] == "success"
    assert response.data["image"] == base64.b64encode(b"translated_image_bytes").decode(
        "utf-8"
    )
    mock_service.translate_manga_page.assert_called_once_with(
        b"file_content", "English"
    )


# --- Les DEUX formes que la production rend reellement ----------------------
#
# `test_manga_clean_lab_view` ci-dessus mocke un retour `bytes`. Or le seul
# adaptateur qui sert `inpaint_text_bubbles` en production,
# `BrainAPIAdapter.inpaint_text_bubbles`, est type `-> str` et rend la valeur
# d'une cle nommee `image_url_or_b64` : jamais des `bytes`.
#
# Les deux formes REELLES -- une data URL complete et du base64 nu -- n'etaient
# donc couvertes par rien. Si la branche `startswith("data:")` de
# `_to_raw_base64` disparaissait, le test aux `bytes` resterait vert pendant que
# la production renverrait au frontend une chaine prefixee, que `MangaLabPage`
# prefixe A NOUVEAU : `data:image/png;base64,data:image/jpeg;base64,...`, soit
# une image cassee sans une seule erreur nulle part.


def _clean_with(monkeypatch_result, dummy_image, username):
    """Joue la vue avec un moteur qui rend `monkeypatch_result`."""
    factory = RequestFactory()
    user = User.objects.create_user(username=username)
    request = factory.post("/api/v1/manga-lab/clean/", {"image": dummy_image})
    force_authenticate(request, user=user)

    engine = MagicMock()
    engine.inpaint_text_bubbles.return_value = monkeypatch_result
    container = get_container()
    container.inference.inference_engine.override(engine)
    try:
        with patch("animetix.api.labs.manga.deduct_berrix"):
            return MangaCleanLabView.as_view()(request)
    finally:
        container.inference.inference_engine.reset_last_overriding()


@pytest.mark.django_db
def test_clean_strips_the_prefix_of_a_full_data_url(dummy_image):
    """Forme rendue par `UnifiedInferenceAdapter` / `image_gen_mixin`."""
    response = _clean_with(
        "data:image/jpeg;base64,QUJD", dummy_image, "cleaner_dataurl"
    )

    assert response.status_code == 200
    assert response.data["image"] == "QUJD", (
        "le prefixe doit etre retire : le frontend le repose lui-meme, et deux "
        "prefixes empiles rendent une image cassee sans erreur"
    )


@pytest.mark.django_db
def test_clean_passes_bare_base64_through_untouched(dummy_image):
    """Forme rendue par `BrainAPIAdapter` : du base64 deja nu."""
    response = _clean_with("QUJD", dummy_image, "cleaner_bare")

    assert response.status_code == 200
    assert response.data["image"] == "QUJD"


@pytest.mark.django_db
def test_clean_does_not_charge_when_the_engine_returns_an_unusable_shape(dummy_image):
    """La regle que la vue documente : l'encodage reste DANS le `try`, donc une
    forme inattendue leve AVANT tout debit. Sans ce garde, une reponse
    malformee du brain se solderait par un 500 ET un prelevement."""
    factory = RequestFactory()
    user = User.objects.create_user(username="cleaner_broken")
    request = factory.post("/api/v1/manga-lab/clean/", {"image": dummy_image})
    force_authenticate(request, user=user)

    engine = MagicMock()
    engine.inpaint_text_bubbles.return_value = {"pas": "une image"}
    container = get_container()
    container.inference.inference_engine.override(engine)
    try:
        with patch("animetix.api.labs.manga.deduct_berrix") as debit:
            response = MangaCleanLabView.as_view()(request)
    finally:
        container.inference.inference_engine.reset_last_overriding()

    assert response.status_code == 500
    debit.assert_not_called()
