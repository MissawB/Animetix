"""Export et import de la bibliothèque manga d'un utilisateur."""

from unittest.mock import patch

import pytest
from animetix.models import (
    FavoriteManga,
    MangaCategory,
    MangaChapter,
    MangaReadingProgress,
    MediaItem,
)
from django.contrib.auth.models import User
from django.urls import reverse
from rest_framework.test import APIClient

EXTERNAL_ID = "suwayomi:5104384223103778991:50"
IDENTITIES = {
    50: {
        "url": "/catalogue/naruto/",
        "sourceId": "5104384223103778991",
        "title": "Naruto",
    }
}


@pytest.fixture
def library(db):
    client = APIClient()
    user = User.objects.create_user(username="collector", password="pw")
    client.force_authenticate(user=user)
    manga = MediaItem.objects.create(
        external_id=EXTERNAL_ID, media_type="Manga", title="Naruto"
    )
    chapter = MangaChapter.objects.create(manga=manga, number=1.0, external_id="1")
    favorite = FavoriteManga.objects.create(user=user, manga=manga, status="reading")
    category = MangaCategory.objects.create(user=user, name="À lire", position=0)
    category.favorites.add(favorite)
    MangaReadingProgress.objects.create(
        user=user, chapter=chapter, last_page_read=12, is_read=False, is_bookmarked=True
    )
    return client, user, manga, chapter


@pytest.mark.django_db
def test_export_requires_authentication():
    assert APIClient().get(reverse("api_library_export")).status_code in (401, 403)


@pytest.mark.django_db
def test_export_carries_the_portable_identity(library):
    client, *_ = library
    with patch(
        "animetix.api.core.library_backup._suwayomi_identities", return_value=IDENTITIES
    ):
        payload = client.get(reverse("api_library_export")).json()

    work = payload["works"][0]
    assert work["external_id"] == EXTERNAL_ID
    assert work["source_id"] == "5104384223103778991"
    assert work["url"] == "/catalogue/naruto/"
    assert payload["portable"] is True


@pytest.mark.django_db
def test_export_carries_favourite_categories_and_progress(library):
    client, *_ = library
    with patch(
        "animetix.api.core.library_backup._suwayomi_identities", return_value=IDENTITIES
    ):
        payload = client.get(reverse("api_library_export")).json()

    work = payload["works"][0]
    assert work["favorite_status"] == "reading"
    assert work["categories"] == ["À lire"]
    assert work["chapters"] == [
        {"number": 1.0, "last_page_read": 12, "is_read": False, "is_bookmarked": True}
    ]
    assert payload["categories"] == [{"name": "À lire", "position": 0}]


@pytest.mark.django_db
def test_export_skips_a_work_with_nothing_to_say(library):
    """Le fichier décrit une bibliothèque, pas un catalogue : une œuvre ni
    favorite, ni catégorisée, ni entamée n'y figure pas."""
    client, user, *_ = library
    MediaItem.objects.create(
        external_id="suwayomi:1:999", media_type="Manga", title="Jamais touché"
    )
    with patch(
        "animetix.api.core.library_backup._suwayomi_identities", return_value=IDENTITIES
    ):
        payload = client.get(reverse("api_library_export")).json()

    assert [w["title"] for w in payload["works"]] == ["Naruto"]


@pytest.mark.django_db
def test_export_marks_non_portable_when_identity_is_missing(library):
    """Suwayomi répond (pas d'exception), mais ne rend pas l'identité de CETTE
    œuvre précise — retirée côté source, par exemple. Distinct du cas
    injoignable : ici `_suwayomi_identities` réussit, elle rend juste un
    dictionnaire qui ne contient pas l'œuvre exportée."""
    client, *_ = library
    with patch(
        "animetix.api.core.library_backup._suwayomi_identities", return_value={}
    ):
        payload = client.get(reverse("api_library_export")).json()

    assert payload["portable"] is False
    assert payload["works"][0]["url"] is None


@pytest.mark.django_db
def test_export_survives_an_unreachable_suwayomi(library):
    """Le fichier reste utilisable pour restaurer LA MÊME instance : c'est le cas
    d'usage principal. Il s'annonce simplement non portable."""
    from adapters.persistence.suwayomi_adapter import SuwayomiUnavailableError

    client, *_ = library
    with patch(
        "animetix.api.core.library_backup._suwayomi_identities",
        side_effect=SuwayomiUnavailableError("down"),
    ):
        res = client.get(reverse("api_library_export"))

    assert res.status_code == 200
    payload = res.json()
    assert payload["portable"] is False
    assert payload["works"][0]["url"] is None
    # L'external_id reste là : la restauration sur la même instance marche.
    assert payload["works"][0]["external_id"] == EXTERNAL_ID


@pytest.mark.django_db
def test_export_refuses_a_url_whose_source_id_does_not_match(library):
    """Symétrique du garde-fou côté import
    (`test_import_ignores_a_portable_identity_whose_source_id_moved`) :
    Suwayomi peut rendre une url pour un `sourceId` différent de celui de
    l'`external_id` LOCAL (instance réindexée) — l'export ne doit pas
    prétendre que cette url décrit cette œuvre-ci sur une autre instance.
    L'œuvre reste restaurable par `external_id` sur CETTE instance."""
    client, *_ = library
    with patch(
        "animetix.api.core.library_backup._suwayomi_identities",
        return_value={
            50: {
                "url": "/catalogue/naruto/",
                "sourceId": "UNE_AUTRE_SOURCE",
                "title": "Naruto",
            }
        },
    ):
        payload = client.get(reverse("api_library_export")).json()

    assert payload["portable"] is False
    assert payload["works"][0]["url"] is None
    assert payload["works"][0]["external_id"] == EXTERNAL_ID


def _file(works, version=1, fmt="animetix-manga-library"):
    return {
        "format": fmt,
        "version": version,
        "exported_at": "2026-08-05T12:00:00Z",
        "portable": True,
        "categories": [{"name": "À lire", "position": 0}],
        "works": works,
    }


NARUTO = {
    "external_id": EXTERNAL_ID,
    "source_id": "5104384223103778991",
    "url": "/catalogue/naruto/",
    "title": "Naruto",
    "favorite_status": "reading",
    "last_read_chapter": 1.0,
    "categories": ["À lire"],
    "chapters": [
        {"number": 1.0, "last_page_read": 12, "is_read": False, "is_bookmarked": True}
    ],
}


@pytest.mark.django_db
def test_import_requires_authentication():
    res = APIClient().post(
        reverse("api_library_import"), _file([NARUTO]), format="json"
    )
    assert res.status_code in (401, 403)


@pytest.mark.django_db
def test_import_restores_favourite_categories_and_progress(library):
    client, user, manga, chapter = library
    FavoriteManga.objects.all().delete()
    MangaCategory.objects.all().delete()
    MangaReadingProgress.objects.all().delete()

    res = client.post(reverse("api_library_import"), _file([NARUTO]), format="json")

    assert res.status_code == 200
    assert res.json()["applied"] == 1
    favorite = FavoriteManga.objects.get(user=user, manga=manga)
    assert favorite.status == "reading"
    assert [c.name for c in favorite.categories.all()] == ["À lire"]
    row = MangaReadingProgress.objects.get(user=user, chapter=chapter)
    assert (row.last_page_read, row.is_read, row.is_bookmarked) == (12, False, True)


@pytest.mark.django_db
def test_import_restores_the_exact_state_the_export_produced(library):
    """Le test que la conception réclame explicitement (section « Tests » du
    document) : un aller-retour export -> base vidée -> import doit
    restaurer l'état à l'identique. Sans lui, les deux moitiés (export,
    import) ne se sont jamais vraiment parlé dans le corpus — tous les
    autres tests d'import partent du dict `NARUTO` écrit à la main, jamais
    de la réponse réelle de `LibraryExportView`. Un renommage silencieux
    d'un champ côté export (`last_read_chapter` -> `lastReadChapter`, par
    exemple) ne serait jamais détecté par ces autres tests."""
    client, user, manga, chapter = library
    # Valeur non triviale AVANT l'export : si la clé se perdait en route, la
    # ligne réimportée retomberait au défaut du modèle (0.0), pas à 3.0.
    FavoriteManga.objects.filter(user=user, manga=manga).update(last_read_chapter=3.0)

    with patch(
        "animetix.api.core.library_backup._suwayomi_identities", return_value=IDENTITIES
    ):
        exported = client.get(reverse("api_library_export")).json()

    FavoriteManga.objects.all().delete()
    MangaCategory.objects.all().delete()
    MangaReadingProgress.objects.all().delete()

    with patch(
        "animetix.api.core.library_backup._suwayomi_identities", return_value=IDENTITIES
    ):
        res = client.post(reverse("api_library_import"), exported, format="json")

    assert res.status_code == 200
    assert res.json()["applied"] == 1
    favorite = FavoriteManga.objects.get(user=user, manga=manga)
    assert favorite.status == "reading"
    assert favorite.last_read_chapter == 3.0
    assert [c.name for c in favorite.categories.all()] == ["À lire"]
    row = MangaReadingProgress.objects.get(user=user, chapter=chapter)
    assert (row.last_page_read, row.is_read, row.is_bookmarked) == (12, False, True)


# La règle la plus importante de l'import : il ne recule jamais. Sans elle,
# réimporter un vieux fichier effacerait la lecture faite depuis.
@pytest.mark.django_db
def test_import_never_moves_a_value_backwards(library):
    client, user, manga, chapter = library
    MangaReadingProgress.objects.filter(user=user, chapter=chapter).update(
        last_page_read=40, is_read=True, is_bookmarked=True
    )

    older = dict(NARUTO)
    older["chapters"] = [
        {"number": 1.0, "last_page_read": 3, "is_read": False, "is_bookmarked": False}
    ]
    res = client.post(reverse("api_library_import"), _file([older]), format="json")

    # Sans ces deux assertions, un import qui échouerait purement et simplement
    # (400/500, rien d'appliqué) laisserait ce test vert : il prouverait que
    # rien n'a reculé, pas que l'import a réellement tourné.
    assert res.status_code == 200
    assert res.json()["applied"] == 1
    favorite = FavoriteManga.objects.get(user=user, manga=manga)
    assert favorite.last_read_chapter == 1.0  # `older` ne l'a pas touché : ça monte
    row = MangaReadingProgress.objects.get(user=user, chapter=chapter)
    assert row.last_page_read == 40
    assert row.is_read is True
    assert row.is_bookmarked is True


@pytest.mark.django_db
def test_import_turns_flags_on_for_an_existing_progress_row(library):
    """Chemin `bulk_update` : la fixture a (12, False, True). Ici les deux
    drapeaux doivent MONTER sur une ligne qui existe déjà — direction jamais
    exercée ailleurs, où seule la préservation d'un `True` déjà présent est
    testée (`test_import_never_moves_a_value_backwards`), jamais le
    faux -> vrai sur une ligne EXISTANTE (le seul test qui vérifie un
    `(False, True)` restauré, `test_import_restores_favourite_categories_and_progress`,
    supprime d'abord les lignes et passe donc par `to_create`, pas
    `to_update`)."""
    client, user, _manga, chapter = library
    MangaReadingProgress.objects.filter(user=user, chapter=chapter).update(
        last_page_read=12, is_read=False, is_bookmarked=False
    )
    work = dict(NARUTO)
    work["chapters"] = [
        {"number": 1.0, "last_page_read": 20, "is_read": True, "is_bookmarked": True}
    ]

    res = client.post(reverse("api_library_import"), _file([work]), format="json")

    assert res.json()["applied"] == 1
    row = MangaReadingProgress.objects.get(user=user, chapter=chapter)
    assert (row.last_page_read, row.is_read, row.is_bookmarked) == (20, True, True)


@pytest.mark.django_db
def test_import_never_lowers_last_read_chapter(library):
    client, user, manga, _chapter = library
    FavoriteManga.objects.filter(user=user, manga=manga).update(last_read_chapter=5.0)

    older = dict(NARUTO)
    older["last_read_chapter"] = 1.0
    res = client.post(reverse("api_library_import"), _file([older]), format="json")

    # Sans elle, un import qui échouerait purement et simplement (400/500,
    # rien d'appliqué) laisserait ce test vert pour la mauvaise raison.
    assert res.json()["applied"] == 1
    favorite = FavoriteManga.objects.get(user=user, manga=manga)
    assert favorite.last_read_chapter == 5.0


@pytest.mark.django_db
def test_import_resolves_by_portable_identity_when_the_external_id_is_unknown(library):
    """Le cœur de la portabilité : l'id interne diffère d'une instance à l'autre,
    le couple (sourceId, url) non.

    Deux candidats locaux sont présents (Naruto et un leurre) pour que le test
    puisse réellement détecter un rattachement à la mauvaise œuvre : sans
    second candidat, `FavoriteManga.objects.filter(...).exists()` serait vrai
    même si l'import ne faisait rien, puisque la fixture crée déjà ce favori.
    """
    client, user, manga, chapter = library
    FavoriteManga.objects.all().delete()
    decoy = MediaItem.objects.create(
        external_id="suwayomi:5104384223103778991:51",
        media_type="Manga",
        title="One Piece",
    )
    foreign = dict(NARUTO)
    foreign["external_id"] = "suwayomi:5104384223103778991:9999"  # id d'ailleurs

    with patch(
        "animetix.api.core.library_backup._suwayomi_identities",
        return_value={
            50: {
                "url": "/catalogue/naruto/",
                "sourceId": "5104384223103778991",
                "title": "Naruto",
            },
            51: {
                "url": "/catalogue/one-piece/",
                "sourceId": "5104384223103778991",
                "title": "One Piece",
            },
        },
    ):
        res = client.post(
            reverse("api_library_import"), _file([foreign]), format="json"
        )

    assert res.json()["applied"] == 1
    favorite = FavoriteManga.objects.get(user=user)
    assert favorite.manga_id == manga.id
    assert not FavoriteManga.objects.filter(manga=decoy).exists()


@pytest.mark.django_db
def test_import_ignores_a_portable_identity_whose_source_id_moved(library):
    """Simule une réinstallation de Suwayomi : l'id numérique 50 ne pointe
    plus vers la même source qu'avant. Un couple (source_id, url) construit
    sur ce mensonge ne doit jamais s'attacher à l'œuvre locale — exactement le
    scénario que la portabilité est censée gérer, pris en défaut si le
    `sourceId` rendu par Suwayomi n'est pas revérifié."""
    client, user, manga, _chapter = library
    FavoriteManga.objects.all().delete()
    foreign = dict(NARUTO)
    foreign["external_id"] = "suwayomi:5104384223103778991:9999"

    with patch(
        "animetix.api.core.library_backup._suwayomi_identities",
        return_value={
            50: {
                "url": "/catalogue/naruto/",
                "sourceId": "UNE_AUTRE_SOURCE",
                "title": "Naruto",
            }
        },
    ):
        res = client.post(
            reverse("api_library_import"), _file([foreign]), format="json"
        )

    body = res.json()
    assert body["applied"] == 0
    assert [s["title"] for s in body["skipped"]] == ["Naruto"]
    assert not FavoriteManga.objects.filter(user=user, manga=manga).exists()


@pytest.mark.django_db
def test_import_applies_known_works_even_when_suwayomi_is_unreachable(library):
    """La conception l'exige explicitement : Suwayomi injoignable ne doit pas
    empêcher de restaurer ce qui est déjà résolu par external_id local — seule
    la résolution par identité portable en dépend."""
    from adapters.persistence.suwayomi_adapter import SuwayomiUnavailableError

    client, user, manga, _chapter = library
    FavoriteManga.objects.all().delete()
    orphan = dict(NARUTO)
    orphan.update(
        external_id="suwayomi:1:404",
        source_id="1",
        url="/nulle-part/",
        title="Introuvable",
    )

    with patch(
        "animetix.api.core.library_backup._suwayomi_identities",
        side_effect=SuwayomiUnavailableError("down"),
    ):
        res = client.post(
            reverse("api_library_import"), _file([NARUTO, orphan]), format="json"
        )

    body = res.json()
    assert body["applied"] == 1
    assert [s["title"] for s in body["skipped"]] == ["Introuvable"]
    assert FavoriteManga.objects.filter(user=user, manga=manga).exists()


@pytest.mark.django_db
def test_import_lists_a_work_it_cannot_resolve_and_applies_the_others(library):
    client, user, manga, _chapter = library
    FavoriteManga.objects.all().delete()
    orphan = dict(NARUTO)
    orphan.update(
        external_id="suwayomi:1:404",
        source_id="1",
        url="/nulle-part/",
        title="Introuvable",
    )

    with patch(
        "animetix.api.core.library_backup._suwayomi_identities", return_value={}
    ):
        res = client.post(
            reverse("api_library_import"), _file([NARUTO, orphan]), format="json"
        )

    body = res.json()
    assert body["applied"] == 1
    assert [s["title"] for s in body["skipped"]] == ["Introuvable"]
    assert FavoriteManga.objects.filter(user=user, manga=manga).exists()


@pytest.mark.django_db
def test_import_never_resolves_by_title(library):
    """Un titre identique ne doit JAMAIS suffire : rattacher une progression à la
    mauvaise œuvre est pire que ne rien restaurer."""
    client, *_ = library
    FavoriteManga.objects.all().delete()
    impostor = dict(NARUTO)
    impostor.update(external_id="suwayomi:999:1", source_id="999", url="/ailleurs/")

    with patch(
        "animetix.api.core.library_backup._suwayomi_identities", return_value={}
    ):
        body = client.post(
            reverse("api_library_import"), _file([impostor]), format="json"
        ).json()

    assert body["applied"] == 0
    assert [s["title"] for s in body["skipped"]] == ["Naruto"]


@pytest.mark.django_db
def test_import_creates_missing_categories_and_reuses_existing_ones(library):
    client, user, *_ = library
    work = dict(NARUTO)
    work["categories"] = ["À lire", "Favoris absolus"]

    res = client.post(reverse("api_library_import"), _file([work]), format="json")

    # Sans elles, un import qui échouerait purement et simplement laisserait
    # ce test vert : aucune catégorie des deux ne serait créée, mais
    # l'assertion sur `names` ne le verrait pas si elle portait sur un
    # ensemble vide comparé à un ensemble vide attendu par erreur.
    assert res.status_code == 200
    assert res.json()["applied"] == 1
    names = set(MangaCategory.objects.filter(user=user).values_list("name", flat=True))
    assert names == {"À lire", "Favoris absolus"}


@pytest.mark.django_db
def test_import_creates_no_category_when_nothing_resolves(library):
    """Les catégories ne sont créées qu'après la résolution : un fichier dont
    aucune œuvre ne se résout ne doit laisser aucune catégorie vide,
    jamais rattachée à un favori."""
    client, user, *_ = library
    FavoriteManga.objects.all().delete()
    MangaCategory.objects.all().delete()
    orphan = dict(NARUTO)
    orphan.update(
        external_id="suwayomi:1:404",
        source_id="1",
        url="/nulle-part/",
        title="Introuvable",
    )

    with patch(
        "animetix.api.core.library_backup._suwayomi_identities", return_value={}
    ):
        res = client.post(reverse("api_library_import"), _file([orphan]), format="json")

    assert res.json()["applied"] == 0
    assert not MangaCategory.objects.filter(user=user).exists()


@pytest.mark.django_db
def test_import_rejects_an_unknown_format(library):
    client, user, *_ = library
    FavoriteManga.objects.all().delete()

    res = client.post(
        reverse("api_library_import"), _file([NARUTO], fmt="autre-chose"), format="json"
    )

    assert res.status_code == 400
    assert not FavoriteManga.objects.filter(user=user).exists()


@pytest.mark.django_db
def test_import_rejects_a_future_version(library):
    client, user, *_ = library
    FavoriteManga.objects.all().delete()

    res = client.post(
        reverse("api_library_import"), _file([NARUTO], version=99), format="json"
    )

    assert res.status_code == 400
    # Distingue ce cas (version VALIDE mais trop grande) de celui d'une
    # version absente/mal typée (`invalid_payload`) : sans cette assertion,
    # `version=True` migrerait silencieusement d'un code d'erreur à l'autre
    # sans qu'aucun test ne le remarque — c'est le message que
    # l'utilisateur verra.
    assert res.json()["error"] == "unsupported_version"
    assert not FavoriteManga.objects.filter(user=user).exists()


@pytest.mark.django_db
def test_import_rejects_a_boolean_version(library):
    """`isinstance(True, int)` est vrai en Python : sans exclusion explicite,
    `"version": true` passerait la garde de version."""
    client, user, *_ = library
    FavoriteManga.objects.all().delete()

    res = client.post(
        reverse("api_library_import"), _file([NARUTO], version=True), format="json"
    )

    assert res.status_code == 400
    assert not FavoriteManga.objects.filter(user=user).exists()


@pytest.mark.parametrize(
    "body",
    [
        [1, 2],
        "x",
        3,
        {"format": "animetix-manga-library", "version": 1, "works": "abc"},
        {"format": "animetix-manga-library", "version": 1, "works": [1, 2]},
        {
            "format": "animetix-manga-library",
            "version": 1,
            "works": [],
            "categories": ["a"],
        },
    ],
)
@pytest.mark.django_db
def test_import_rejects_a_malformed_file_with_400_not_500(library, body):
    """L'entrée est un fichier fourni par l'utilisateur : une racine qui n'est
    pas un objet, ou des listes `works`/`categories` qui ne contiennent pas
    que des objets, doivent rendre 400 (un fichier incompréhensible), jamais
    un 500 issu d'un `AttributeError` sur `.get()`."""
    client, user, *_ = library
    FavoriteManga.objects.all().delete()

    res = client.post(reverse("api_library_import"), body, format="json")

    assert res.status_code == 400
    assert not FavoriteManga.objects.filter(user=user).exists()


@pytest.mark.django_db
def test_import_ignores_an_unreadable_chapter_number_without_crashing(library):
    """Ce que ce test prouve réellement : la branche `ValueError` de
    `_to_float` sur une chaîne non numérique (`"abc"`). Il NE distingue PAS
    le `continue` explicite sur `number is None` dans `_apply_work` — retirer
    ce `continue` laisse `numbers[None] = entry`, et
    `MangaChapter.objects.filter(number__in=[None])` produit `number IN
    (NULL)`, qui ne matche jamais rien et ne lève pas non plus (vérifié par
    mutation) : ce test resterait vert sans lui. Le `continue` est gardé dans
    le code pour la lisibilité (un commentaire y explique pourquoi), pas
    parce que ce test le validerait."""
    client, user, manga, chapter = library
    work = dict(NARUTO)
    work["chapters"] = [
        {
            "number": "abc",
            "last_page_read": 5,
            "is_read": False,
            "is_bookmarked": False,
        }
    ]

    res = client.post(reverse("api_library_import"), _file([work]), format="json")

    assert res.status_code == 200
    assert res.json()["applied"] == 1
    # Chapitre illisible = traité comme absent : la progression posée par la
    # fixture (page 12) ne bouge pas.
    row = MangaReadingProgress.objects.get(user=user, chapter=chapter)
    assert row.last_page_read == 12


@pytest.mark.django_db
def test_import_coerces_a_stringified_chapter_number(library):
    """Django coercerait `"1.0"` -> `1.0` côté requête SQL ; sans conversion
    explicite côté Python AVANT de construire le dict `numbers`, la clé
    restait la chaîne `"1.0"` et `numbers[chapter.number]` levait un
    KeyError. Vérifie que la conversion est faite en amont, pas seulement
    espérée de la requête."""
    client, user, manga, chapter = library
    work = dict(NARUTO)
    work["chapters"] = [
        {
            "number": "1.0",
            "last_page_read": 30,
            "is_read": False,
            "is_bookmarked": False,
        }
    ]

    res = client.post(reverse("api_library_import"), _file([work]), format="json")

    assert res.status_code == 200
    assert res.json()["applied"] == 1
    row = MangaReadingProgress.objects.get(user=user, chapter=chapter)
    assert row.last_page_read == 30


@pytest.mark.django_db
def test_import_ignores_a_non_boolean_is_read_or_is_bookmarked_value(library):
    """`bool("false")` vaut `True` en Python : un fichier bricolé à la main
    avec `"is_read": "false"` ne doit JAMAIS marquer le chapitre lu — et
    comme ces deux drapeaux ne reculent jamais (`or`), un mensonge accepté
    ici serait définitif. Seul `True` littéral doit compter."""
    client, user, manga, chapter = library
    MangaReadingProgress.objects.filter(user=user, chapter=chapter).update(
        is_read=False, is_bookmarked=False
    )
    work = dict(NARUTO)
    work["chapters"] = [
        {
            "number": 1.0,
            "last_page_read": 12,
            "is_read": "false",
            "is_bookmarked": "0",
        }
    ]

    res = client.post(reverse("api_library_import"), _file([work]), format="json")

    assert res.status_code == 200
    row = MangaReadingProgress.objects.get(user=user, chapter=chapter)
    assert row.is_read is False
    assert row.is_bookmarked is False


@pytest.mark.django_db
def test_import_ignores_non_numeric_progress_values_without_crashing(library):
    client, user, manga, _chapter = library
    work = dict(NARUTO)
    work["last_read_chapter"] = "beaucoup"
    work["chapters"] = [
        {
            "number": 1.0,
            "last_page_read": "douze",
            "is_read": False,
            "is_bookmarked": False,
        }
    ]

    res = client.post(reverse("api_library_import"), _file([work]), format="json")

    assert res.status_code == 200
    assert res.json()["applied"] == 1


@pytest.mark.django_db
def test_import_ignores_an_unknown_favorite_status(library):
    """Un statut hors des choix du modèle est ignoré, pas persisté tel quel :
    sur sqlite ce serait silencieux, sur Postgres (prod) un statut trop long
    provoquerait un DataError que la suite locale ne verrait jamais."""
    client, user, manga, _chapter = library
    FavoriteManga.objects.all().delete()
    work = dict(NARUTO)
    work["favorite_status"] = "poney"

    res = client.post(reverse("api_library_import"), _file([work]), format="json")

    assert res.status_code == 200
    assert res.json()["applied"] == 1
    favorite = FavoriteManga.objects.get(user=user, manga=manga)
    assert favorite.status == "reading"  # défaut du modèle, jamais "poney"


@pytest.mark.django_db
def test_import_ignores_an_oversized_category_name(library):
    client, user, *_ = library
    work = dict(NARUTO)
    work["categories"] = ["x" * 51]  # MangaCategory.name a max_length=50

    res = client.post(reverse("api_library_import"), _file([work]), format="json")

    assert res.status_code == 200
    assert res.json()["applied"] == 1
    assert not MangaCategory.objects.filter(user=user, name__startswith="xxx").exists()


@pytest.mark.parametrize("value", ["1e400", "nan", 10**400, 3_000_000_000])
@pytest.mark.django_db
def test_import_survives_unbounded_or_non_finite_numbers(library, value):
    """JSON n'a pas de borne d'entier ni de garde-fou sur l'infini. Seul
    `10**400` (un entier JSON, pas une chaîne) plante réellement ICI :
    `float(10**400)` lève `OverflowError` sur `last_read_chapter`, AVANT
    même la boucle des chapitres. Les trois autres valeurs passent ce test
    par un effet de bord de requête (le `number` correspondant ne matche
    jamais un chapitre réel) plutôt que par une vraie preuve — voir
    `test_import_ignores_a_non_finite_progress_value_on_a_matched_chapter`
    et `test_import_ignores_an_oversized_page_count_instead_of_clamping_it`
    pour la preuve sur un chapitre réellement résolu."""
    client, user, manga, chapter = library
    work = dict(NARUTO)
    work["last_read_chapter"] = value
    work["chapters"] = [
        {
            "number": value,
            "last_page_read": value,
            "is_read": False,
            "is_bookmarked": False,
        }
    ]

    res = client.post(reverse("api_library_import"), _file([work]), format="json")

    assert res.status_code == 200


@pytest.mark.parametrize("value", ["1e400", "nan"])
@pytest.mark.django_db
def test_import_ignores_a_non_finite_progress_value_on_a_matched_chapter(
    library, value
):
    """Contrairement au cas où `number` lui-même est non-fini (aucun chapitre
    ne matche jamais l'infini ou NaN, donc `_to_int` n'est jamais appelé sur
    `last_page_read`), ici le chapitre existe bel et bien : `_to_int` reçoit
    vraiment `"1e400"`/`"nan"` et doit survivre à `int(inf)`/`int(nan)`."""
    client, user, manga, chapter = library
    work = dict(NARUTO)
    work["chapters"] = [
        {
            "number": 1.0,  # matche le chapitre réel de la fixture
            "last_page_read": value,
            "is_read": False,
            "is_bookmarked": False,
        }
    ]

    res = client.post(reverse("api_library_import"), _file([work]), format="json")

    assert res.status_code == 200
    row = MangaReadingProgress.objects.get(user=user, chapter=chapter)
    assert row.last_page_read == 12  # valeur illisible ignorée, rien n'a bougé


@pytest.mark.django_db
def test_import_ignores_an_oversized_page_count_instead_of_clamping_it(library):
    """`last_page_read` est un `IntegerField` : 32 bits signés sur Postgres.
    Un compteur au-delà de la borne est traité comme ABSENT, pas fabriqué par
    troncature à la borne : cette dernière option paraît raisonnable, mais
    « ne recule jamais » la rendrait irréversible — un octet corrompu
    épinglerait `last_page_read` à `2_147_483_647` pour toujours, et même un
    réimport correct ensuite ne pourrait plus le corriger (`max()` ne recule
    pas). La valeur de la fixture (12) doit donc rester intacte, pas grimper
    à la borne."""
    client, user, manga, chapter = library
    work = dict(NARUTO)
    work["chapters"] = [
        {
            "number": 1.0,
            "last_page_read": 3_000_000_000,  # > 2_147_483_647
            "is_read": False,
            "is_bookmarked": False,
        }
    ]

    res = client.post(reverse("api_library_import"), _file([work]), format="json")

    assert res.status_code == 200
    row = MangaReadingProgress.objects.get(user=user, chapter=chapter)
    assert row.last_page_read == 12  # inchangé, pas clampé à 2_147_483_647


@pytest.mark.django_db
def test_import_resolves_a_portable_identity_whose_source_id_is_an_int(library):
    """Le mock des autres tests code toujours `sourceId` en chaîne ; si une
    version de Suwayomi le rend en nombre, une comparaison `== ` non
    normalisée en type serait TOUJOURS fausse (`int != str`) et la résolution
    portable mourrait en silence, avec la suite verte puisque le mock ne
    montre jamais ce cas."""
    client, user, manga, _chapter = library
    FavoriteManga.objects.all().delete()
    foreign = dict(NARUTO)
    foreign["external_id"] = "suwayomi:5104384223103778991:9999"

    with patch(
        "animetix.api.core.library_backup._suwayomi_identities",
        return_value={
            50: {
                "url": "/catalogue/naruto/",
                "sourceId": 5104384223103778991,  # entier, pas une chaîne
                "title": "Naruto",
            }
        },
    ):
        res = client.post(
            reverse("api_library_import"), _file([foreign]), format="json"
        )

    assert res.json()["applied"] == 1
    assert FavoriteManga.objects.filter(user=user, manga=manga).exists()


@pytest.mark.django_db
def test_import_rejects_too_many_categories_after_merging_declared_and_per_work_names(
    library,
):
    """Le plafond sur `categories` (liste déclarée en tête de fichier) ne
    suffit pas : une seule œuvre résolue peut en citer, à elle seule, plus que
    le plafond entier. C'est le total FUSIONNÉ qui doit tenir dessous."""
    client, user, *_ = library
    from animetix.api.core.library_backup import MAX_CATEGORIES

    work = dict(NARUTO)
    work["categories"] = [f"cat-{i}" for i in range(MAX_CATEGORIES + 1)]

    res = client.post(reverse("api_library_import"), _file([work]), format="json")

    assert res.status_code == 400
    assert not MangaCategory.objects.filter(user=user, name__startswith="cat-").exists()


@pytest.mark.django_db
def test_import_rejects_too_many_chapters(library):
    """`MAX_CHAPTERS` est patché à une petite valeur : reproduire le vrai
    plafond de production nécessiterait un fichier de plusieurs dizaines de
    milliers d'entrées rien que pour le dépasser, coûteux à construire et à
    sérialiser pour ce que le test vérifie (le même chemin de code, quelle
    que soit la valeur du seuil)."""
    client, user, *_ = library
    work = dict(NARUTO)
    work["chapters"] = [
        {
            "number": float(i),
            "last_page_read": 0,
            "is_read": False,
            "is_bookmarked": False,
        }
        for i in range(5)
    ]

    with patch("animetix.api.core.library_backup.MAX_CHAPTERS", 3):
        res = client.post(reverse("api_library_import"), _file([work]), format="json")

    assert res.status_code == 400


@pytest.mark.django_db
def test_import_rejects_a_missing_version_truthfully(library):
    """Une version absente n'est pas « trop récente » : dire ça serait faux.
    Distinct de `test_import_rejects_a_future_version`, qui porte sur une
    version VALIDE mais trop grande."""
    client, user, *_ = library
    FavoriteManga.objects.all().delete()
    body = _file([NARUTO])
    del body["version"]

    res = client.post(reverse("api_library_import"), body, format="json")

    assert res.status_code == 400
    assert res.json()["error"] == "invalid_payload"
    assert not FavoriteManga.objects.filter(user=user).exists()


@pytest.mark.django_db
def test_import_reports_a_partial_restore_when_chapters_have_no_local_match(library):
    """Les `MangaChapter` sont créés PARESSEUSEMENT (à l'ouverture de la liste
    des chapitres d'une œuvre) : une œuvre retrouvée sur une autre instance
    peut avoir son `MediaItem` local sans un seul chapitre. Le favori EST
    restauré (`applied` la compte), mais la progression par chapitre est
    entièrement perdue — `partial` doit le dire ; `skipped` mentirait
    (l'œuvre est bien rattachée), et se taire complètement mentirait aussi
    (le rapport annoncerait « restaurée » en cachant la perte)."""
    client, user, manga, _chapter = library
    work = dict(NARUTO)
    work["chapters"] = [
        {"number": 99.0, "last_page_read": 5, "is_read": False, "is_bookmarked": False}
    ]

    res = client.post(reverse("api_library_import"), _file([work]), format="json")

    body = res.json()
    assert body["applied"] == 1
    assert body["skipped"] == []
    assert body["partial"] == [{"title": "Naruto", "missing_chapters": 1}]
    assert FavoriteManga.objects.filter(user=user, manga=manga).exists()


@pytest.mark.django_db
def test_import_partial_count_reflects_only_the_unmatched_chapters(library):
    """Le compte de `partial` porte sur ce qui n'a PAS matché, pas sur le
    total demandé : une œuvre pour laquelle un chapitre matche et un autre
    non doit rendre `missing_chapters: 1`, et le chapitre qui matche doit
    quand même voir sa progression appliquée."""
    client, user, manga, chapter = library
    work = dict(NARUTO)
    work["chapters"] = [
        {"number": 1.0, "last_page_read": 20, "is_read": False, "is_bookmarked": False},
        {"number": 99.0, "last_page_read": 5, "is_read": False, "is_bookmarked": False},
    ]

    res = client.post(reverse("api_library_import"), _file([work]), format="json")

    body = res.json()
    assert body["applied"] == 1
    assert body["partial"] == [{"title": "Naruto", "missing_chapters": 1}]
    row = MangaReadingProgress.objects.get(user=user, chapter=chapter)
    assert row.last_page_read == 20


@pytest.mark.django_db
def test_import_does_not_count_a_resolved_work_where_nothing_was_written(library):
    """M3, même face que C1 : une œuvre résolue mais sans `favorite_status`
    ET sans un seul chapitre matché ne doit pas compter dans `applied` — il
    ne s'est rien passé du tout pour elle, même si sa résolution a réussi.
    Elle apparaît quand même dans `partial` (sa progression déclarée est
    perdue), mais pas dans `skipped` (l'œuvre EST identifiée localement)."""
    client, user, *_ = library
    work = dict(NARUTO)
    del work["favorite_status"]
    work["chapters"] = [
        {"number": 99.0, "last_page_read": 5, "is_read": False, "is_bookmarked": False}
    ]

    res = client.post(reverse("api_library_import"), _file([work]), format="json")

    body = res.json()
    assert body["applied"] == 0
    assert body["skipped"] == []
    assert body["partial"] == [{"title": "Naruto", "missing_chapters": 1}]


@pytest.mark.django_db
def test_import_ignores_an_out_of_range_last_read_chapter(library):
    """Même raisonnement que P1 pour `last_page_read` : une valeur aberrante
    ne doit pas s'écrire via `max()`. `last_read_chapter` passait par
    `_to_float` seule, sans borne, alors que la même fabrication-permanente
    s'y applique tout autant qu'à un `IntegerField`."""
    client, user, manga, _chapter = library
    work = dict(NARUTO)
    work["last_read_chapter"] = 1e300

    res = client.post(reverse("api_library_import"), _file([work]), format="json")

    assert res.status_code == 200
    favorite = FavoriteManga.objects.get(user=user, manga=manga)
    assert favorite.last_read_chapter == 0.0  # inchangé (défaut du modèle), pas 1e300


@pytest.mark.django_db
def test_import_pins_the_chapter_number_bound_at_one_hundred_thousand(library):
    """Épingle la VALEUR de `_MAX_CHAPTER_NUMBER` (100 000), pas seulement
    l'existence d'une borne : le test à `1e300` reste vert si la borne bouge
    d'un facteur cent (c'est un jugement métier, contrairement à `_to_int`
    qui s'appuie sur la borne d'un `IntegerField` Postgres). Juste au-dessus
    de la borne : absent, jamais clampé — sur un favori encore à 0.0, sinon
    « ignoré » et « clampé à la borne déjà écrite » seraient indistinguables.
    À la borne exacte : la valeur s'écrit telle quelle."""
    client, user, manga, _chapter = library

    above = dict(NARUTO)
    above["last_read_chapter"] = 100_000.5
    res = client.post(reverse("api_library_import"), _file([above]), format="json")
    assert res.status_code == 200
    favorite = FavoriteManga.objects.get(user=user, manga=manga)
    assert favorite.last_read_chapter == 0.0  # au-dessus = absent, pas clampé

    at_bound = dict(NARUTO)
    at_bound["last_read_chapter"] = 100_000.0
    res = client.post(reverse("api_library_import"), _file([at_bound]), format="json")
    assert res.status_code == 200
    favorite.refresh_from_db()
    assert favorite.last_read_chapter == 100_000.0  # la borne elle-même passe


@pytest.mark.django_db
def test_import_round_trips_through_the_portable_identity_path(library):
    """L'autre aller-retour : `test_import_restores_the_exact_state_the_export_produced`
    se re-résout par `external_id`, donc la moitié `(sourceId, url)` du
    contrat de format n'était assertée que par des dicts écrits à la main.
    Ici, le fichier EXPORTÉ (non retouché) est rejoué sur une instance
    « réinstallée » : le même Suwayomi a réindexé l'œuvre sous un autre id
    interne (50 -> 60), donc l'`external_id` du fichier ne résout plus rien —
    seule l'identité portable produite par l'export peut rattacher la
    progression. Un renommage silencieux de `source_id`/`url` côté export
    passerait sous tous les autres tests d'import ; celui-ci le voit."""
    client, user, manga, chapter = library
    with patch(
        "animetix.api.core.library_backup._suwayomi_identities", return_value=IDENTITIES
    ):
        exported = client.get(reverse("api_library_export")).json()

    FavoriteManga.objects.all().delete()
    MangaCategory.objects.all().delete()
    MangaReadingProgress.objects.all().delete()
    # L'instance a réindexé : même source, même url, autre id interne.
    manga.external_id = "suwayomi:5104384223103778991:60"
    manga.save(update_fields=["external_id"])

    with patch(
        "animetix.api.core.library_backup._suwayomi_identities",
        return_value={
            60: {
                "url": "/catalogue/naruto/",
                "sourceId": "5104384223103778991",
                "title": "Naruto",
            }
        },
    ):
        res = client.post(reverse("api_library_import"), exported, format="json")

    assert res.status_code == 200
    assert res.json()["applied"] == 1
    favorite = FavoriteManga.objects.get(user=user, manga=manga)
    assert favorite.status == "reading"
    assert [c.name for c in favorite.categories.all()] == ["À lire"]
    row = MangaReadingProgress.objects.get(user=user, chapter=chapter)
    assert (row.last_page_read, row.is_read, row.is_bookmarked) == (12, False, True)


@pytest.mark.django_db
def test_import_requests_row_locks_on_the_existing_progress_read(library):
    """`select_for_update()` est silencieusement omis par sqlite
    (`has_select_for_update` est faux) : le verrou lui-même ne peut pas être
    prouvé ici, seulement sa DEMANDE. Sans elle, le `max()` de fusion se
    calcule sur une lecture non verrouillée et une écriture concurrente (le
    lecteur qui tourne une page pendant l'import) serait écrasée sur
    Postgres — la suite locale resterait verte. Ce test épingle la présence
    de l'appel sur la lecture des progressions existantes."""
    from django.db.models.query import QuerySet

    client, user, _manga, _chapter = library
    locked_models = []
    original = QuerySet.select_for_update

    def recording(self, *args, **kwargs):
        locked_models.append(self.model.__name__)
        return original(self, *args, **kwargs)

    with patch.object(QuerySet, "select_for_update", recording):
        res = client.post(reverse("api_library_import"), _file([NARUTO]), format="json")

    assert res.status_code == 200
    assert res.json()["applied"] == 1
    assert "MangaReadingProgress" in locked_models


@pytest.mark.django_db
def test_import_attaches_to_the_exact_name_over_a_whitespace_variant(library):
    """Deux catégories existantes ne différant que par des espaces (` À lire `
    vs `À lire`) : le dict de `_ensure_categories` étant indexé par nom
    nettoyé, l'une écrase l'autre — et laquelle dépendait de l'ordre du
    queryset, non spécifié. Le rattachement doit être déterministe : le nom
    EXACT gagne toujours sur une variante à espaces, quel que soit l'ordre de
    création (ici l'exacte est créée en premier — l'ordre qui perdait avec un
    « dernière ligne gagne »)."""
    client, user, manga, _chapter = library
    FavoriteManga.objects.all().delete()
    MangaCategory.objects.all().delete()
    exact = MangaCategory.objects.create(user=user, name="À lire", position=0)
    MangaCategory.objects.create(user=user, name=" À lire ", position=1)

    res = client.post(reverse("api_library_import"), _file([NARUTO]), format="json")

    assert res.status_code == 200
    favorite = FavoriteManga.objects.get(user=user, manga=manga)
    assert [c.id for c in favorite.categories.all()] == [exact.id]


@pytest.mark.django_db
def test_import_attaches_to_the_oldest_when_no_exact_name_exists(library):
    """Même entrée pathologique, sans candidate au nom exact : entre ` À lire`
    et `À lire `, la plus ANCIENNE gagne — un choix arbitraire mais stable,
    là où « dernière ligne du queryset » pouvait changer d'un import à
    l'autre."""
    client, user, manga, _chapter = library
    FavoriteManga.objects.all().delete()
    MangaCategory.objects.all().delete()
    oldest = MangaCategory.objects.create(user=user, name=" À lire", position=0)
    MangaCategory.objects.create(user=user, name="À lire ", position=1)

    res = client.post(reverse("api_library_import"), _file([NARUTO]), format="json")

    assert res.status_code == 200
    favorite = FavoriteManga.objects.get(user=user, manga=manga)
    assert [c.id for c in favorite.categories.all()] == [oldest.id]


@pytest.mark.django_db
def test_import_portable_resolution_only_queries_works_from_cited_sources(library):
    """La résolution portable ne doit pas énumérer tout le catalogue
    `suwayomi:*` local : seules les œuvres des sources CITÉES par le fichier
    sont candidates au rattachement `(sourceId, url)`. Une bibliothèque
    locale de milliers d'œuvres réparties sur d'autres sources ne doit pas
    finir dans la requête GraphQL (client à 15 s) pour restaurer un fichier
    qui n'en cite qu'une."""
    client, user, manga, _chapter = library
    FavoriteManga.objects.all().delete()
    MediaItem.objects.create(
        external_id="suwayomi:999:77", media_type="Manga", title="Autre source"
    )
    foreign = dict(NARUTO)
    foreign["external_id"] = "suwayomi:5104384223103778991:9999"  # id d'ailleurs

    queried = []

    def record(ids):
        queried.append(sorted(ids))
        return IDENTITIES

    with patch(
        "animetix.api.core.library_backup._suwayomi_identities", side_effect=record
    ):
        res = client.post(
            reverse("api_library_import"), _file([foreign]), format="json"
        )

    # La résolution marche toujours (c'est le test-témoin : borner ne doit
    # rien casser)...
    assert res.json()["applied"] == 1
    assert FavoriteManga.objects.filter(user=user, manga=manga).exists()
    # ... mais l'œuvre de la source 999, jamais citée par le fichier, n'a
    # pas été demandée à Suwayomi.
    assert queried == [[50]]


@pytest.mark.django_db
def test_import_skips_suwayomi_when_no_unresolved_work_has_a_source_id(library):
    """Si aucune œuvre non résolue ne porte de `source_id`, il n'existe aucun
    couple portable à chercher : appeler Suwayomi ne servirait à rien et
    coûterait l'aller-retour (15 s de timeout si l'instance est injoignable)."""
    client, user, *_ = library
    FavoriteManga.objects.all().delete()
    orphan = dict(NARUTO)
    orphan.update(external_id="suwayomi:1:404", title="Introuvable")
    del orphan["source_id"]
    del orphan["url"]

    with patch(
        "animetix.api.core.library_backup._suwayomi_identities", return_value={}
    ) as identities:
        res = client.post(reverse("api_library_import"), _file([orphan]), format="json")

    body = res.json()
    assert body["applied"] == 0
    assert [s["title"] for s in body["skipped"]] == ["Introuvable"]
    identities.assert_not_called()


@pytest.mark.django_db
def test_import_reuses_an_existing_category_with_stray_whitespace(library):
    """Une catégorie enregistrée avec des espaces superflus par un AUTRE
    chemin que cet import (l'API de catégories, par exemple) ne doit pas
    être dupliquée : sans comparaison par nom NETTOYÉ des deux côtés, un
    `filter(name__in=wanted)` chercherait la version déjà nettoyée et ne
    trouverait jamais la version historique à espaces."""
    client, user, *_ = library
    MangaCategory.objects.all().delete()
    MangaCategory.objects.create(user=user, name=" À lire ", position=0)

    res = client.post(reverse("api_library_import"), _file([NARUTO]), format="json")

    assert res.status_code == 200
    names = list(MangaCategory.objects.filter(user=user).values_list("name", flat=True))
    assert names == [" À lire "]  # réutilisée telle quelle, jamais dupliquée


# --- Les deux avalements de `SuwayomiUnavailableError` doivent laisser une trace
#
# `library_backup.py` n'avait AUCUN logger. Ses deux `except
# SuwayomiUnavailableError` degradaient donc en silence :
#
#  - a l'export, `portable = False` -- l'utilisateur le voit au moins dans le
#    fichier produit, mais rien ne dit POURQUOI ;
#  - a la restauration, `identities = {}` -- la resolution par identite
#    portable ne rend plus rien, les oeuvres tombent dans `skipped`, et
#    absolument rien n'explique la difference entre « source injoignable » et
#    « oeuvre reellement introuvable ». Ces deux causes menent au meme corps de
#    reponse.
#
# C'est le meme defaut que partout ailleurs dans ce depot : une degradation
# invisible qui se lit comme un fonctionnement normal.


def test_export_says_why_the_file_is_not_portable(library):
    """On asserte sur le logger DU MODULE, pas via `caplog` : le logger
    `animetix` porte `propagate: False` dans les reglages Django, donc ses
    enregistrements n'atteignent jamais le handler que `caplog` pose sur la
    racine. Un test ecrit avec `caplog` echouerait ici pour une raison qui
    n'est pas celle qu'il mesure."""
    from adapters.persistence.suwayomi_adapter import SuwayomiUnavailableError
    from animetix.api.core import library_backup

    client, _user, _manga, _chapter = library

    with (
        patch(
            "animetix.api.core.library_backup._suwayomi_identities",
            side_effect=SuwayomiUnavailableError("down"),
        ),
        patch.object(library_backup.logger, "warning") as warn,
    ):
        res = client.get(reverse("api_library_export"))

    assert res.status_code == 200
    assert warn.called, "la non-portabilite n'a laisse aucune trace"
    assert "portable" in " ".join(str(c) for c in warn.call_args_list).lower()


def test_restore_says_why_portable_resolution_yielded_nothing(library):
    """Sans cette trace, « source injoignable » et « oeuvre introuvable »
    rendent exactement le meme corps de reponse."""
    from adapters.persistence.suwayomi_adapter import SuwayomiUnavailableError

    client, _user, _manga, _chapter = library
    FavoriteManga.objects.all().delete()
    orphan = dict(NARUTO)
    orphan.update(
        external_id="suwayomi:1:404",
        source_id="1",
        url="/nulle-part/",
        title="Introuvable",
    )

    from animetix.api.core import library_backup

    with (
        patch(
            "animetix.api.core.library_backup._suwayomi_identities",
            side_effect=SuwayomiUnavailableError("down"),
        ),
        patch.object(library_backup.logger, "warning") as warn,
    ):
        client.post(
            reverse("api_library_import"), _file([NARUTO, orphan]), format="json"
        )

    assert warn.called, "la degradation de la resolution portable est silencieuse"
    assert "suwayomi" in " ".join(str(c) for c in warn.call_args_list).lower()
