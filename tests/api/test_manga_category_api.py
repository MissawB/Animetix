import pytest
from animetix.models import FavoriteManga, MangaCategory, MediaItem
from django.contrib.auth.models import User
from django.urls import reverse
from rest_framework.test import APIClient


@pytest.fixture
def client_and_user(db):
    client = APIClient()
    user = User.objects.create_user(username="librarian", password="pw")
    client.force_authenticate(user=user)
    MediaItem.objects.create(
        external_id="suwayomi:1:809", media_type="Manga", title="OPM"
    )
    return client, user


@pytest.mark.django_db
def test_categories_require_authentication(api_client):
    assert api_client.get(reverse("api_library_categories")).status_code == 403


@pytest.mark.django_db
def test_create_list_rename_delete(client_and_user):
    client, user = client_and_user
    url = reverse("api_library_categories")

    created = client.post(url, {"name": "Shonen"}, format="json")
    assert created.status_code == 201
    assert created.data["name"] == "Shonen"
    assert created.data["position"] == 0

    listing = client.get(url)
    assert [row["name"] for row in listing.data] == ["Shonen"]
    assert listing.data[0]["manga_count"] == 0

    detail = reverse(
        "api_library_category_detail", kwargs={"category_id": created.data["id"]}
    )
    renamed = client.patch(detail, {"name": "Shōnen"}, format="json")
    assert renamed.status_code == 200
    assert renamed.data["name"] == "Shōnen"

    assert client.delete(detail).status_code == 200
    assert MangaCategory.objects.filter(user=user).count() == 0


@pytest.mark.django_db
def test_duplicate_and_empty_names_are_rejected(client_and_user):
    client, _user = client_and_user
    url = reverse("api_library_categories")
    client.post(url, {"name": "Shonen"}, format="json")

    duplicate = client.post(url, {"name": "Shonen"}, format="json")
    empty = client.post(url, {"name": "  "}, format="json")

    assert duplicate.status_code == 400
    assert empty.status_code == 400
    # Deux causes distinctes, deux messages distincts.
    assert duplicate.data["error"] != empty.data["error"]


@pytest.mark.django_db
def test_reorder_rewrites_positions(client_and_user):
    client, _user = client_and_user
    url = reverse("api_library_categories")
    first = client.post(url, {"name": "A"}, format="json").data
    second = client.post(url, {"name": "B"}, format="json").data

    res = client.post(
        reverse("api_library_categories_reorder"),
        {"ordered_ids": [second["id"], first["id"]]},
        format="json",
    )

    assert res.status_code == 200
    assert [row["name"] for row in res.data] == ["B", "A"]


@pytest.mark.django_db
def test_assigning_categories_adds_the_manga_to_the_library(client_and_user):
    client, user = client_and_user
    category = client.post(
        reverse("api_library_categories"), {"name": "Shonen"}, format="json"
    ).data

    res = client.put(
        reverse("api_manga_categories", kwargs={"media_id": "suwayomi:1:809"}),
        {"category_ids": [category["id"]]},
        format="json",
    )

    assert res.status_code == 200
    assert res.data["added_to_library"] is True
    assert [row["name"] for row in res.data["categories"]] == ["Shonen"]
    assert FavoriteManga.objects.filter(user=user).count() == 1


@pytest.mark.django_db
def test_assigning_returns_204_for_a_manga_absent_from_the_catalog(client_and_user):
    client, _user = client_and_user
    res = client.put(
        reverse("api_manga_categories", kwargs={"media_id": "suwayomi:1:nope"}),
        {"category_ids": []},
        format="json",
    )
    assert res.status_code == 204


@pytest.mark.django_db
def test_categories_are_isolated_between_users(client_and_user):
    client, user = client_and_user
    mine = client.post(
        reverse("api_library_categories"), {"name": "À moi"}, format="json"
    ).data

    other_client = APIClient()
    other = User.objects.create_user(username="intruder", password="pw")
    other_client.force_authenticate(user=other)

    # Il ne voit pas ma catégorie…
    assert other_client.get(reverse("api_library_categories")).data == []
    # …ne peut pas la renommer…
    detail = reverse("api_library_category_detail", kwargs={"category_id": mine["id"]})
    assert (
        other_client.patch(detail, {"name": "Volée"}, format="json").status_code == 404
    )
    # …ni la supprimer…
    assert other_client.delete(detail).status_code == 404
    # …ni s'en servir pour classer une œuvre.
    assigned = other_client.put(
        reverse("api_manga_categories", kwargs={"media_id": "suwayomi:1:809"}),
        {"category_ids": [mine["id"]]},
        format="json",
    )
    assert assigned.status_code == 400
    # …ni la glisser dans un réordonnancement : c'est le chemin par lequel un
    # identifiant étranger se faufile dans une liste, et il doit rejeter tout
    # le lot sans réécrire une seule position.
    theirs = other_client.post(
        reverse("api_library_categories"), {"name": "À eux"}, format="json"
    ).data
    reordered = other_client.post(
        reverse("api_library_categories_reorder"),
        {"ordered_ids": [mine["id"], theirs["id"]]},
        format="json",
    )
    assert reordered.status_code == 400
    assert MangaCategory.objects.get(pk=theirs["id"]).position == 0

    assert MangaCategory.objects.get(pk=mine["id"]).name == "À moi"
    assert MangaCategory.objects.get(pk=mine["id"]).user_id == user.id
    assert MangaCategory.objects.get(pk=mine["id"]).favorites.count() == 0


@pytest.mark.django_db
def test_favorites_listing_exposes_category_ids(client_and_user):
    client, _user = client_and_user
    category = client.post(
        reverse("api_library_categories"), {"name": "Shonen"}, format="json"
    ).data
    client.put(
        reverse("api_manga_categories", kwargs={"media_id": "suwayomi:1:809"}),
        {"category_ids": [category["id"]]},
        format="json",
    )

    listing = client.get(reverse("api_favorite_manga_list"))

    assert listing.status_code == 200
    assert listing.data[0]["category_ids"] == [category["id"]]


@pytest.mark.django_db
def test_get_categories_of_a_manga_reports_library_membership(client_and_user):
    client, _user = client_and_user
    url = reverse("api_manga_categories", kwargs={"media_id": "suwayomi:1:809"})

    before = client.get(url)
    assert before.status_code == 200
    assert before.data == {"categories": [], "in_library": False}

    category = client.post(
        reverse("api_library_categories"), {"name": "Shonen"}, format="json"
    ).data
    client.put(url, {"category_ids": [category["id"]]}, format="json")

    after = client.get(url)
    assert after.data["in_library"] is True
    assert [row["name"] for row in after.data["categories"]] == ["Shonen"]


@pytest.mark.django_db
def test_favorites_listing_avoids_n_plus_1_on_categories(
    client_and_user, django_assert_num_queries
):
    client, user = client_and_user
    category = client.post(
        reverse("api_library_categories"), {"name": "Shonen"}, format="json"
    ).data

    manga_ids = ["suwayomi:1:809"]
    for i in range(2):
        media_id = f"suwayomi:1:{900 + i}"
        MediaItem.objects.create(
            external_id=media_id, media_type="Manga", title=f"Extra {i}"
        )
        manga_ids.append(media_id)

    for media_id in manga_ids:
        client.put(
            reverse("api_manga_categories", kwargs={"media_id": media_id}),
            {"category_ids": [category["id"]]},
            format="json",
        )

    list_url = reverse("api_favorite_manga_list")

    # Mesuré : 3 requêtes qu'il y ait 1 ou 3 favoris (le queryset de base est
    # exécuté une fois ; les 3 sous-requêtes de comptage sont des Subquery
    # corrélées annotées sur ce même queryset, donc incluses dans son unique
    # SELECT ; `.prefetch_related("categories")` ajoute UNE requête groupée
    # pour tous les favoris) — sans le prefetch, une requête de catégories
    # serait émise par favori, donc ce nombre grimperait avec leur nombre.
    with django_assert_num_queries(3):
        response = client.get(list_url)
    assert len(response.data) == 3


@pytest.mark.django_db
def test_booleans_are_not_accepted_as_category_ids(client_and_user):
    """`bool` hérite de `int` : sans garde explicite, `[True]` passait la
    validation et Django le convertissait en `1` — l'utilisateur se retrouvait
    avec la catégorie n°1 affectée sans l'avoir demandée."""
    client, user = client_and_user
    category = client.post(
        reverse("api_library_categories"), {"name": "Shonen"}, format="json"
    ).data
    # La catégorie n°1 de ce compte est une cible réelle pour la coercition.
    assert MangaCategory.objects.filter(user=user).count() == 1

    url = reverse("api_manga_categories", kwargs={"media_id": "suwayomi:1:809"})
    for payload in ([True], [False], [category["id"], True]):
        response = client.put(url, {"category_ids": payload}, format="json")
        assert response.status_code == 400, payload

    # Et surtout : rien n'a été affecté au passage.
    assert MangaCategory.objects.get(pk=category["id"]).favorites.count() == 0


@pytest.mark.django_db
def test_booleans_are_not_accepted_in_reorder(client_and_user):
    client, _user = client_and_user
    url = reverse("api_library_categories")
    first = client.post(url, {"name": "A"}, format="json").data
    second = client.post(url, {"name": "B"}, format="json").data

    response = client.post(
        reverse("api_library_categories_reorder"),
        {"ordered_ids": [second["id"], True]},
        format="json",
    )

    assert response.status_code == 400
    # L'ordre d'origine est intact.
    assert MangaCategory.objects.get(pk=first["id"]).position == 0
    assert MangaCategory.objects.get(pk=second["id"]).position == 1
