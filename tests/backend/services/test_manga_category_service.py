import pytest
from animetix.models import FavoriteManga, MangaCategory, MediaItem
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
