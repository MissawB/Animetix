import pytest
from adapters.persistence.django_manga_category_repository_adapter import (
    DjangoMangaCategoryRepositoryAdapter,
)
from animetix.models import FavoriteManga, MangaCategory, MediaItem
from django.contrib.auth.models import User


@pytest.fixture
def fixtures(db):
    user = User.objects.create_user(username="reader", password="pw")
    manga = MediaItem.objects.create(
        external_id="suwayomi:1:809", media_type="Manga", title="OPM"
    )
    favorite = FavoriteManga.objects.create(user=user, manga=manga)
    return user, manga, favorite


def test_list_categories_counts_and_orders(fixtures):
    user, _manga, favorite = fixtures
    second = MangaCategory.objects.create(user=user, name="Seinen", position=2)
    first = MangaCategory.objects.create(user=user, name="Shonen", position=1)
    first.favorites.add(favorite)

    repo = DjangoMangaCategoryRepositoryAdapter()
    rows = repo.list_categories(user)

    assert [row["name"] for row in rows] == ["Shonen", "Seinen"]
    assert rows[0]["manga_count"] == 1
    assert rows[1]["manga_count"] == 0
    assert rows[0]["id"] == first.id and rows[1]["id"] == second.id


def test_list_categories_is_scoped_to_the_user(fixtures):
    user, _manga, _favorite = fixtures
    other = User.objects.create_user(username="someone_else", password="pw")
    MangaCategory.objects.create(user=other, name="Pas la mienne")

    repo = DjangoMangaCategoryRepositoryAdapter()

    assert repo.list_categories(user) == []


def test_set_favorite_categories_replaces_the_whole_set(fixtures):
    user, _manga, favorite = fixtures
    a = MangaCategory.objects.create(user=user, name="A")
    b = MangaCategory.objects.create(user=user, name="B")
    c = MangaCategory.objects.create(user=user, name="C")
    repo = DjangoMangaCategoryRepositoryAdapter()

    repo.set_favorite_categories(favorite, [a, b])
    repo.set_favorite_categories(favorite, [b, c])

    assert sorted(cat.name for cat in favorite.categories.all()) == ["B", "C"]


def test_set_positions_rewrites_the_order(fixtures):
    user, _manga, _favorite = fixtures
    a = MangaCategory.objects.create(user=user, name="A", position=1)
    b = MangaCategory.objects.create(user=user, name="B", position=2)
    repo = DjangoMangaCategoryRepositoryAdapter()

    repo.set_positions(user, [b.id, a.id])

    b.refresh_from_db()
    a.refresh_from_db()
    assert (b.position, a.position) == (0, 1)


def test_get_or_create_favorite_is_idempotent(fixtures):
    user, manga, favorite = fixtures
    repo = DjangoMangaCategoryRepositoryAdapter()

    found, created = repo.get_or_create_favorite(user, manga)

    assert found.pk == favorite.pk
    assert created is False


def test_delete_category_leaves_favorites_untouched(fixtures):
    user, _manga, favorite = fixtures
    to_delete = MangaCategory.objects.create(user=user, name="Delete Me", position=1)
    to_keep = MangaCategory.objects.create(user=user, name="Keep Me", position=2)
    repo = DjangoMangaCategoryRepositoryAdapter()

    to_delete.favorites.add(favorite)
    to_keep.favorites.add(favorite)

    repo.delete_category(to_delete)

    # Favorite still exists
    favorite.refresh_from_db()
    assert favorite.pk is not None

    # Other category survived
    to_keep.refresh_from_db()
    assert to_keep.pk is not None

    # Deleted category is gone
    assert not MangaCategory.objects.filter(pk=to_delete.pk).exists()

    # Favorite still has the other category
    remaining_cats = [cat.name for cat in favorite.categories.all()]
    assert remaining_cats == ["Keep Me"]
