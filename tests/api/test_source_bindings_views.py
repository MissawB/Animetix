"""Routes des liaisons de sources.

La regle de permission n'est pas cosmetique : la DECOUVERTE reveille la VM
Suwayomi et lance des recherches, la LECTURE des liaisons ne touche a rien.
"""

from unittest.mock import MagicMock

import pytest
from animetix.containers import get_container
from animetix.models import MangaSourceBinding, MediaItem
from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework.test import APIClient

# `source_discovery_service` et `source_activation_service` sont resolus en
# production via `@inject`/`Provide[Container.core.X]` (voir
# source_bindings.py). Une fois cable par `container.wire(...)` (dans
# AnimetixConfig.ready()), la resolution passe par l'INSTANCE
# `get_container()`, pas par la classe `Container` : ce sont deux objets
# differents (`Container()` copie ses providers a l'instanciation), et
# overrider la classe ne touche jamais ce que la vue recoit reellement --
# verifie empiriquement, une bascule muette laisserait un vrai appel reseau
# passer. C'est l'inverse du precedent de
# `library_migration.py`/`suwayomi.py:_lifecycle()`, qui eux appellent
# `Container.xxx()` DIRECTEMENT (sans `@inject`) et doivent donc etre
# overrides sur la classe.
#
# `suwayomi_adapter` suit la meme regle par coherence et par defense en
# profondeur : `MangaSourceBindingListView` ne le consulte via AUCUN chemin
# aujourd'hui (d'ou l'assertion `assert_not_called()` plus bas), mais si une
# evolution future l'injectait via `@inject`, seule une surcharge sur
# l'instance l'intercepterait -- verifie par mutation, voir le rapport de
# tache.
_container = get_container()


@pytest.fixture
def manga(db):
    return MediaItem.objects.create(
        external_id="one-piece", media_type="Manga", title="One Piece"
    )


@pytest.fixture
def binding(manga):
    return MangaSourceBinding.objects.create(
        manga=manga,
        source_id="111",
        suwayomi_manga_id="42",
        source_name="Scan VF",
        extension_pkg="pkg.scanvf",
        lang="fr",
        matched_title="One Piece",
        chapter_count=1196,
    )


@pytest.fixture
def auth_client(db):
    user = get_user_model().objects.create_user(username="lecteur", password="x")
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def discovery():
    fake = MagicMock()
    fake.discover.return_value = {"bindings": [], "suggestions": [], "unreachable": []}
    _container.core.source_discovery_service.override(fake)
    yield fake
    _container.core.source_discovery_service.reset_last_overriding()
    _container.core.source_discovery_service.reset()


@pytest.mark.django_db
def test_lire_les_liaisons_est_public_et_ne_touche_PAS_suwayomi(manga, binding):
    """Le dividende des colonnes denormalisees : un visiteur anonyme, machine
    eteinte, voit ou l'oeuvre existe."""
    fake_adapter = MagicMock()
    _container.persistence.suwayomi_adapter.override(fake_adapter)
    try:
        res = APIClient().get(reverse("api_manga_source_bindings", args=["one-piece"]))
    finally:
        _container.persistence.suwayomi_adapter.reset_last_overriding()
        _container.persistence.suwayomi_adapter.reset()

    assert res.status_code == 200
    body = res.json()
    assert body[0]["source_name"] == "Scan VF"
    assert body[0]["lang"] == "fr"
    assert body[0]["chapter_count"] == 1196
    fake_adapter.assert_not_called()
    assert not fake_adapter.method_calls


@pytest.mark.django_db
def test_la_decouverte_est_refusee_a_un_anonyme(manga, discovery):
    res = APIClient().post(
        reverse("api_manga_source_bindings_discover", args=["one-piece"]),
        {"sources": [{"id": "111", "name": "Scan VF", "lang": "fr", "pkg": "p"}]},
        format="json",
    )

    assert res.status_code in (401, 403)
    discovery.discover.assert_not_called()


@pytest.mark.django_db
def test_la_decouverte_transmet_les_sources_du_client(manga, discovery, auth_client):
    sources = [{"id": "111", "name": "Scan VF", "lang": "fr", "pkg": "p"}]

    res = auth_client.post(
        reverse("api_manga_source_bindings_discover", args=["one-piece"]),
        {"sources": sources},
        format="json",
    )

    assert res.status_code == 200
    discovery.discover.assert_called_once_with("one-piece", sources, extension_pkg=None)


@pytest.mark.django_db
def test_la_decouverte_lit_le_parametre_extension(manga, discovery, auth_client):
    """Le depliage d'une extension (Task 10) passe par `?extension=<pkg>` : la
    vue doit le transmettre au service tel quel."""
    sources = [{"id": "md-en", "name": "MangaDex", "lang": "en", "pkg": "p"}]

    res = auth_client.post(
        reverse("api_manga_source_bindings_discover", args=["one-piece"])
        + "?extension=p",
        {"sources": sources},
        format="json",
    )

    assert res.status_code == 200
    discovery.discover.assert_called_once_with("one-piece", sources, extension_pkg="p")


@pytest.mark.django_db
def test_au_dela_du_plafond_la_reponse_est_un_400_explicite(manga, auth_client):
    """400 et non une troncature silencieuse : tronquer ferait croire a une
    decouverte complete."""
    from core.domain.services.source_discovery_service import TooManySourcesError

    fake = MagicMock()
    fake.discover.side_effect = TooManySourcesError("41 > 40")
    _container.core.source_discovery_service.override(fake)
    try:
        res = auth_client.post(
            reverse("api_manga_source_bindings_discover", args=["one-piece"]),
            {"sources": [{"id": str(i)} for i in range(41)]},
            format="json",
        )
    finally:
        _container.core.source_discovery_service.reset_last_overriding()
        _container.core.source_discovery_service.reset()

    assert res.status_code == 400
    assert res.json()["error"] == "too_many_sources"


@pytest.mark.django_db
def test_activer_est_refuse_a_un_anonyme(binding):
    res = APIClient().post(
        reverse("api_manga_source_binding_activate", args=[binding.id])
    )
    assert res.status_code in (401, 403)


@pytest.mark.django_db
def test_activer_appelle_le_service(binding, auth_client):
    fake = MagicMock()
    fake.activate.return_value = {
        "binding_id": binding.id,
        "synced": 3,
        "unavailable": 0,
    }
    _container.core.source_activation_service.override(fake)
    try:
        res = auth_client.post(
            reverse("api_manga_source_binding_activate", args=[binding.id])
        )
    finally:
        _container.core.source_activation_service.reset_last_overriding()
        _container.core.source_activation_service.reset()

    assert res.status_code == 200
    assert res.json()["synced"] == 3
    fake.activate.assert_called_once_with(binding.id)


@pytest.mark.django_db
def test_une_source_muette_rend_409_et_non_500(binding, auth_client):
    """La bascule est refusee et annulee cote service ; la vue doit le traduire
    en refus explicite, pas laisser remonter une 500 opaque."""
    from core.domain.services.source_activation_service import EmptySourceError

    fake = MagicMock()
    fake.activate.side_effect = EmptySourceError(
        "Scan VF (fr) n'a rendu aucun chapitre"
    )
    _container.core.source_activation_service.override(fake)
    try:
        res = auth_client.post(
            reverse("api_manga_source_binding_activate", args=[binding.id])
        )
    finally:
        _container.core.source_activation_service.reset_last_overriding()
        _container.core.source_activation_service.reset()

    assert res.status_code == 409
    assert res.json()["error"] == "empty_source"
