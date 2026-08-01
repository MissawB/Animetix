import pytest
from adapters.persistence.django_manga_category_repository_adapter import (
    DjangoMangaCategoryRepositoryAdapter,
)
from animetix.models import FavoriteManga, MangaCategory, MediaItem
from core.domain.services.manga_category_service import (
    CategoryError,
    MangaCategoryService,
)
from django.contrib.auth.models import User
from django.db import IntegrityError


@pytest.mark.django_db
def test_category_name_is_unique_per_user():
    user = User.objects.create_user(username="reader", password="pw")
    MangaCategory.objects.create(user=user, name="Shonen")

    with pytest.raises(IntegrityError):
        MangaCategory.objects.create(user=user, name="Shonen")


@pytest.mark.django_db
def test_two_users_can_share_a_category_name():
    a = User.objects.create_user(username="a", password="pw")
    b = User.objects.create_user(username="b", password="pw")

    MangaCategory.objects.create(user=a, name="Shonen")
    MangaCategory.objects.create(user=b, name="Shonen")

    assert MangaCategory.objects.filter(name="Shonen").count() == 2


@pytest.mark.django_db
def test_deleting_a_category_leaves_the_favorite_alone():
    user = User.objects.create_user(username="reader2", password="pw")
    manga = MediaItem.objects.create(
        external_id="suwayomi:1:809", media_type="Manga", title="OPM"
    )
    favorite = FavoriteManga.objects.create(user=user, manga=manga)
    category = MangaCategory.objects.create(user=user, name="À relire")
    category.favorites.add(favorite)

    category.delete()

    assert FavoriteManga.objects.filter(pk=favorite.pk).exists()


@pytest.mark.django_db
def test_a_favorite_can_belong_to_several_categories():
    user = User.objects.create_user(username="reader3", password="pw")
    manga = MediaItem.objects.create(
        external_id="suwayomi:1:810", media_type="Manga", title="Berserk"
    )
    favorite = FavoriteManga.objects.create(user=user, manga=manga)
    for name in ("Seinen", "À relire"):
        MangaCategory.objects.create(user=user, name=name).favorites.add(favorite)

    assert favorite.categories.count() == 2


@pytest.fixture
def svc(db):
    user = User.objects.create_user(username="svc", password="pw")
    manga = MediaItem.objects.create(
        external_id="suwayomi:1:809", media_type="Manga", title="OPM"
    )
    service = MangaCategoryService(repository=DjangoMangaCategoryRepositoryAdapter())
    return service, user, manga


def test_create_assigns_the_next_position(svc):
    service, user, _manga = svc

    first = service.create(user, "Shonen")
    second = service.create(user, "Seinen")

    assert first["position"] == 0
    assert second["position"] == 1


def test_create_refuses_a_duplicate_name(svc):
    service, user, _manga = svc
    service.create(user, "Shonen")

    with pytest.raises(CategoryError):
        service.create(user, "Shonen")


def test_create_refuses_an_empty_or_too_long_name(svc):
    service, user, _manga = svc

    with pytest.raises(CategoryError):
        service.create(user, "   ")
    with pytest.raises(CategoryError):
        service.create(user, "x" * 51)


def test_reorder_rejects_a_foreign_id(svc):
    """Refuser ne suffit pas : le rejet doit précéder toute écriture.

    `reorder` est le chemin par lequel « un identifiant se glisse dans une
    liste » — un ordre partiellement appliqué laisserait les positions de
    l'appelant réécrites et celle de l'intrus touchée.
    """
    service, user, _manga = svc
    first = service.create(user, "A")
    second = service.create(user, "B")
    other = User.objects.create_user(username="other", password="pw")
    theirs = MangaCategory.objects.create(user=other, name="À eux", position=7)

    with pytest.raises(CategoryError):
        service.reorder(user, [second["id"], theirs.id, first["id"]])

    # Aucune position n'a bougé, ni chez l'appelant ni chez le propriétaire.
    assert MangaCategory.objects.get(pk=first["id"]).position == 0
    assert MangaCategory.objects.get(pk=second["id"]).position == 1
    theirs.refresh_from_db()
    assert theirs.position == 7
    assert theirs.user_id == other.id


def test_rename_rejects_a_foreign_id(svc):
    service, user, _manga = svc
    other = User.objects.create_user(username="other5", password="pw")
    theirs = MangaCategory.objects.create(user=other, name="À eux")

    assert service.rename(user, theirs.id, "Détournée") is None

    theirs.refresh_from_db()
    assert theirs.name == "À eux"


def test_delete_rejects_a_foreign_id(svc):
    service, user, _manga = svc
    other = User.objects.create_user(username="other6", password="pw")
    theirs = MangaCategory.objects.create(user=other, name="À eux")

    assert service.delete(user, theirs.id) is False
    assert MangaCategory.objects.filter(pk=theirs.id).exists()


def test_set_categories_creates_the_favorite_when_missing(svc):
    service, user, manga = svc
    category = service.create(user, "Shonen")

    result = service.set_categories_for_manga(user, "suwayomi:1:809", [category["id"]])

    assert result["added_to_library"] is True
    assert [row["name"] for row in result["categories"]] == ["Shonen"]
    assert FavoriteManga.objects.filter(user=user, manga=manga).exists()


def test_set_categories_replaces_and_does_not_readd_to_library(svc):
    service, user, manga = svc
    FavoriteManga.objects.create(user=user, manga=manga)
    a = service.create(user, "A")
    b = service.create(user, "B")

    service.set_categories_for_manga(user, "suwayomi:1:809", [a["id"]])
    result = service.set_categories_for_manga(user, "suwayomi:1:809", [b["id"]])

    assert result["added_to_library"] is False
    assert [row["name"] for row in result["categories"]] == ["B"]


def test_set_categories_refuses_a_foreign_category(svc):
    """Le refus doit être total : aucune fuite en écriture.

    L'identifiant étranger est rejeté AVANT `get_or_create_favorite`, sinon
    l'appel laisserait derrière lui un favori créé au passage — et l'intrus
    verrait sa catégorie gagner une œuvre qu'il n'a jamais classée.
    """
    service, user, manga = svc
    other = User.objects.create_user(username="other2", password="pw")
    theirs = MangaCategory.objects.create(user=other, name="À eux")

    with pytest.raises(CategoryError):
        service.set_categories_for_manga(user, "suwayomi:1:809", [theirs.id])

    assert not FavoriteManga.objects.filter(user=user, manga=manga).exists()
    assert FavoriteManga.objects.count() == 0
    assert theirs.favorites.count() == 0


def test_clearing_the_last_category_keeps_the_favorite(svc):
    service, user, manga = svc
    category = service.create(user, "Shonen")
    service.set_categories_for_manga(user, "suwayomi:1:809", [category["id"]])

    service.set_categories_for_manga(user, "suwayomi:1:809", [])

    assert FavoriteManga.objects.filter(user=user, manga=manga).exists()


def test_empty_selection_on_an_untracked_manga_does_not_add_it(svc):
    service, user, manga = svc

    result = service.set_categories_for_manga(user, "suwayomi:1:809", [])

    assert result == {"categories": [], "added_to_library": False}
    assert not FavoriteManga.objects.filter(user=user, manga=manga).exists()


def test_delete_keeps_the_favorites(svc):
    service, user, _manga = svc
    category = service.create(user, "Shonen")
    service.set_categories_for_manga(user, "suwayomi:1:809", [category["id"]])

    assert service.delete(user, category["id"]) is True
    assert FavoriteManga.objects.filter(user=user).count() == 1


def test_unknown_manga_yields_none(svc):
    service, user, _manga = svc
    assert service.set_categories_for_manga(user, "suwayomi:1:absent", []) is None
    assert service.list_categories_for_manga(user, "suwayomi:1:absent") is None


def test_listing_reports_library_membership(svc):
    service, user, manga = svc

    before = service.list_categories_for_manga(user, "suwayomi:1:809")
    assert before == {"categories": [], "in_library": False}

    category = service.create(user, "Shonen")
    service.set_categories_for_manga(user, "suwayomi:1:809", [category["id"]])

    after = service.list_categories_for_manga(user, "suwayomi:1:809")
    assert after["in_library"] is True
    assert [row["name"] for row in after["categories"]] == ["Shonen"]
