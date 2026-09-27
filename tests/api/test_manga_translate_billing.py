"""Les Berrix de la traduction de planche : contrôle avant, débit après."""

from unittest.mock import MagicMock

import pytest
from adapters.inference.fallback_adapter import FallbackInferenceAdapter
from animetix.containers import get_container
from animetix.models import Profile, WalletTransaction
from core.domain.services.berrix_economy import FEATURE_BX_COSTS
from core.domain.services.creative.manga_flow import MangaFlowService
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from rest_framework.test import APIClient


class _UnreachableBrainAdapter:
    """Simule le seul adaptateur qui sert `translate_manga_page`/
    `process_manga_page`/`inpaint_text_bubbles` en production
    (`BrainAPIAdapter`, cf. registre de capacités) quand le brain GPU est
    injoignable : l'appel réseau échoue avec une exception générique, comme
    le ferait `httpx` en vrai. Pas besoin d'hériter d'`InferencePort` --
    `CapabilityRegistry` détecte la surcharge par comparaison de fonctions,
    pas par héritage."""

    def detect_objects(self, image_data, candidate_queries, model_id=None):
        # Depuis le 2026-09-19 la traduction commence par les bulles (OwlV2) :
        # un brain injoignable l'est pour cette capacité aussi.
        raise ConnectionError("brain unreachable")

    def process_manga_page(self, image_data):
        raise ConnectionError("brain unreachable")

    def inpaint_text_bubbles(self, image_data, text_placements):
        raise ConnectionError("brain unreachable")

    def translate_manga_page(self, image_data, target_lang="Français"):
        raise ConnectionError("brain unreachable")


@pytest.fixture
def rich_client(db):
    client = APIClient()
    user = User.objects.create_user(username="reader", password="pw")
    Profile.objects.filter(user=user).update(wallet_balance=500)
    client.force_authenticate(user=user)
    return client, user


@pytest.fixture
def mock_flow():
    mock = MagicMock()
    container = get_container()
    container.core.manga_flow_service.override(mock)
    yield mock
    container.core.manga_flow_service.reset_last_overriding()


def _page():
    return SimpleUploadedFile("p.png", b"fake-bytes", content_type="image/png")


@pytest.mark.django_db
def test_a_failed_translation_costs_nothing(rich_client, mock_flow):
    """LE test de cette tâche. `translate_manga_page` n'est servi que par le
    brain GPU : son absence est l'état NORMAL en développement et fréquent en
    production. Facturer cet échec ferait payer l'utilisateur pour une panne
    d'infrastructure."""
    client, user = rich_client
    mock_flow.translate_manga_page.side_effect = RuntimeError("brain down")

    res = client.post(
        reverse("api_manga_translate_lab"), {"image": _page()}, format="multipart"
    )

    assert res.status_code == 500
    assert Profile.objects.get(user=user).wallet_balance == 500
    assert WalletTransaction.objects.filter(user=user).count() == 0


@pytest.mark.django_db
def test_a_successful_translation_is_charged_once(rich_client, mock_flow):
    """Valeur de retour RÉALISTE : `MangaFlowService.translate_manga_page`
    rend toujours ce que rend `inpaint_text_bubbles` -- une `str`, jamais des
    `bytes` (voir `BrainAPIAdapter`, `image_gen_mixin`, et `creative_tasks.py`
    qui fait `.startswith("data:image/")` sur cette même valeur). Un mock qui
    rend des `bytes` masquerait le `TypeError` que `base64.b64encode` lève
    sur une `str` -- c'est exactement ce qui a caché la Critical C1."""
    client, user = rich_client
    mock_flow.translate_manga_page.return_value = (
        "data:image/jpeg;base64,dHJhbnNsYXRlZA=="
    )

    res = client.post(
        reverse("api_manga_translate_lab"), {"image": _page()}, format="multipart"
    )

    assert res.status_code == 200
    assert res.json()["status"] == "success"
    # Base64 NU (sans préfixe data URL) : c'est ce que le frontend attend.
    assert res.json()["image"] == "dHJhbnNsYXRlZA=="
    assert (
        Profile.objects.get(user=user).wallet_balance
        == 500 - FEATURE_BX_COSTS["manga_translate"]
    )
    assert WalletTransaction.objects.filter(user=user).count() == 1


@pytest.mark.django_db
def test_a_zero_balance_never_reaches_the_translation_service(rich_client, mock_flow):
    """Ce test ne discrimine PAS l'ordre contrôle/débit de cette tâche : avec
    l'ancien code (débit avant travail), un solde à zéro rendait déjà 402
    sans jamais appeler le service -- `deduct_berrix` faisait cette même
    vérification avant d'écrire quoi que ce soit. Il documente un invariant
    utile (aucun appel service sans solde) qui doit rester vrai après
    n'importe quelle réorganisation future, mais il ne prouve rien sur
    `ensure_berrix` en particulier."""
    client, user = rich_client
    Profile.objects.filter(user=user).update(wallet_balance=0)

    res = client.post(
        reverse("api_manga_translate_lab"), {"image": _page()}, format="multipart"
    )

    assert res.status_code == 402
    mock_flow.translate_manga_page.assert_not_called()


@pytest.mark.django_db
def test_an_unavailable_backend_is_distinguishable_from_a_crash(rich_client):
    """Chemin RÉEL, pas un mock qui lève sur commande : un vrai
    `MangaFlowService` branché sur un vrai `FallbackInferenceAdapter`, dont
    le seul adaptateur simule l'échec réseau qu'un brain injoignable produit
    (`ConnectionError`, jamais `InfrastructureError` directement — c'est
    `FallbackInferenceAdapter.process_manga_page` qui doit faire cette
    conversion, comme `get_image_embedding` le fait déjà pour les
    embeddings). Sans ce code distinct, l'écran ne peut pas dire
    « indisponible » — la promesse centrale de la fonctionnalité. Et un 500
    accuserait la page ou le réseau au lieu d'une dépendance absente."""
    client, user = rich_client
    real_engine = FallbackInferenceAdapter([_UnreachableBrainAdapter()])
    real_flow = MangaFlowService(
        inference_engine=real_engine,
        llm_service=MagicMock(),
        prompt_manager=MagicMock(),
    )
    container = get_container()
    container.core.manga_flow_service.override(real_flow)
    try:
        res = client.post(
            reverse("api_manga_translate_lab"), {"image": _page()}, format="multipart"
        )
    finally:
        container.core.manga_flow_service.reset_last_overriding()

    assert res.status_code == 503
    assert res.json()["error"] == "translation_unavailable"
    assert Profile.objects.get(user=user).wallet_balance == 500
