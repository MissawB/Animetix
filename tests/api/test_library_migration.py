"""Détection des œuvres dont la source ne répond plus, et migration."""

from unittest.mock import MagicMock, patch

import pytest
from adapters.persistence.suwayomi_adapter import (
    SuwayomiQueryFailed,
    SuwayomiUnavailableError,
)
from animetix.containers import Container
from animetix.models import FavoriteManga, MediaItem
from django.contrib.auth.models import User
from django.urls import reverse
from rest_framework.test import APIClient

LIVE = "suwayomi:111:50"
DEAD = "suwayomi:999:70"


@pytest.fixture
def library(db):
    client = APIClient()
    user = User.objects.create_user(username="reader", password="pw")
    client.force_authenticate(user=user)
    live = MediaItem.objects.create(
        external_id=LIVE, media_type="Manga", title="Naruto"
    )
    dead = MediaItem.objects.create(
        external_id=DEAD, media_type="Manga", title="Berserk"
    )
    local = MediaItem.objects.create(
        external_id="tmdb:1234", media_type="Manga", title="Local"
    )
    for item in (live, dead, local):
        FavoriteManga.objects.create(user=user, manga=item, status="reading")
    return client, user, live, dead


SOURCES = [{"id": "111", "name": "MangaDex", "lang": "en"}]


@pytest.mark.django_db
def test_orphans_requires_authentication():
    assert APIClient().get(reverse("api_library_orphans")).status_code in (401, 403)


@pytest.mark.django_db
def test_orphans_lists_a_work_whose_source_is_gone(library):
    client, *_ = library
    with patch("animetix.api.core.library_migration._sources", return_value=SOURCES):
        payload = client.get(reverse("api_library_orphans")).json()

    assert payload["status"] == "ok"
    assert [o["external_id"] for o in payload["orphans"]] == [DEAD]
    assert payload["orphans"][0]["title"] == "Berserk"
    assert payload["orphans"][0]["source_id"] == "999"


@pytest.mark.django_db
def test_orphans_says_unknown_rather_than_declaring_everything_dead(library):
    """LE test de cette tâche. Suwayomi éteint rend une liste de sources vide :
    sans cette branche, TOUTE la bibliothèque serait annoncée orpheline et
    l'utilisateur migrerait des œuvres qui vont parfaitement bien."""
    client, *_ = library
    with patch(
        "animetix.api.core.library_migration._sources",
        side_effect=SuwayomiUnavailableError("down"),
    ):
        payload = client.get(reverse("api_library_orphans")).json()

    assert payload["status"] == "unknown"
    assert payload["orphans"] == []


@pytest.mark.django_db
def test_orphans_says_unknown_when_the_query_itself_fails(library):
    """Suwayomi JOIGNABLE mais EN ERREUR (mot de passe tourné, 502 pendant un
    démarrage, schéma dérivé) rend `SuwayomiQueryFailed`, pas
    `SuwayomiUnavailableError`. Sans cette branche, `get_sources` avalerait
    l'échec en liste vide et toute la bibliothèque serait déclarée orpheline
    sous un `status: "ok"` qui se prétend fiable."""
    client, *_ = library
    with patch(
        "animetix.api.core.library_migration._sources",
        side_effect=SuwayomiQueryFailed("boom"),
    ):
        payload = client.get(reverse("api_library_orphans")).json()

    assert payload["status"] == "unknown"
    assert payload["orphans"] == []


@pytest.mark.django_db
def test_orphans_says_unknown_when_no_sources_are_installed(library):
    """Une requête qui RÉUSSIT en rendant zéro source ne lève RIEN — elle
    échappe au `except`. Sans ce garde, `installed` resterait vide et CHAQUE
    favori Suwayomi (LIVE compris) sortirait orphelin sous un `status: "ok"`
    qui se prétend fiable. Cet état est indiscernable d'un Suwayomi qui
    démarre et n'a pas fini de charger ses extensions."""
    client, *_ = library
    with patch("animetix.api.core.library_migration._sources", return_value=[]):
        payload = client.get(reverse("api_library_orphans")).json()

    assert payload["status"] == "unknown"
    assert payload["orphans"] == []


@pytest.mark.django_db
def test_orphans_ignores_works_that_have_no_source_to_leave(library):
    """Une œuvre non-Suwayomi n'a pas de source : elle ne peut pas être
    orpheline, et l'annoncer enverrait migrer ce qui n'a nulle part où aller."""
    client, *_ = library
    with patch("animetix.api.core.library_migration._sources", return_value=SOURCES):
        payload = client.get(reverse("api_library_orphans")).json()

    external_ids = [o["external_id"] for o in payload["orphans"]]
    # Non vide : sans cette ligne, une route qui ne renverrait jamais rien
    # passerait le test ci-dessous par vacuité — il faut de vrais orphelins
    # (DEAD) pour que l'absence de l'œuvre locale prouve quelque chose.
    assert external_ids
    assert "tmdb:1234" not in external_ids


@pytest.mark.django_db
def test_source_health_requires_authentication():
    res = APIClient().get(reverse("api_library_source_health"), {"external_id": LIVE})
    assert res.status_code in (401, 403)


@pytest.mark.django_db
def test_source_health_reports_a_work_the_source_no_longer_serves(library):
    """Vérifie le passe-plat vue -> `_probe` (l'état rendu par `_probe`
    devient tel quel le `state` de la réponse). La sémantique réelle de
    "alive"/"empty" — ce que `probe_manga_chapters` fait VRAIMENT côté
    GraphQL — est couverte par `tests/adapters/test_suwayomi_adapter.py`,
    pas ici."""
    client, *_ = library
    with patch("animetix.api.core.library_migration._probe", return_value="empty"):
        res = client.get(reverse("api_library_source_health"), {"external_id": LIVE})

    assert res.json()["state"] == "empty"


@pytest.mark.django_db
def test_source_health_does_not_read_a_failed_query_as_an_empty_work(library):
    """Une requête en échec n'est pas une œuvre vide : dire « empty » ici
    enverrait migrer une œuvre à cause d'un hoquet réseau."""
    client, *_ = library
    with patch(
        "animetix.api.core.library_migration._probe",
        side_effect=SuwayomiQueryFailed("boom"),
    ):
        res = client.get(reverse("api_library_source_health"), {"external_id": LIVE})

    assert res.json()["state"] == "unknown"


@pytest.mark.django_db
def test_sources_calls_the_raising_variant_not_the_swallowing_one():
    """Vérifie le CÂBLAGE de `_sources` elle-même, pas seulement la vue qui la
    mocke dans les autres tests : elle doit appeler `get_sources_or_raise`,
    pas `get_sources`. `get_sources` avale `SuwayomiQueryFailed` en liste
    vide — l'emprunter par erreur ferait redisparaître l'échec AVANT même
    d'atteindre la vue, rouvrant C1 sans qu'aucun test mocké au niveau de la
    vue ne puisse jamais le voir (ils remplacent `_sources` en entier)."""
    from animetix.api.core.library_migration import _sources

    mock_adapter = MagicMock()
    mock_adapter.get_sources_or_raise.side_effect = SuwayomiQueryFailed("boom")
    mock_adapter.get_sources.return_value = []  # le contrat qui avale

    # `library_migration.py` résout via `Container.persistence...` au niveau
    # CLASSE (même précédent que `library_backup.py`/`suwayomi_downloads.py`,
    # point consigné hors scope de cette tâche) : c'est donc bien LÀ, pas sur
    # l'instance `get_container()`, qu'il faut overrider pour atteindre le
    # même provider que le code de production consulte.
    Container.persistence.suwayomi_adapter.override(mock_adapter)
    try:
        with pytest.raises(SuwayomiQueryFailed):
            _sources()
    finally:
        Container.persistence.suwayomi_adapter.reset_last_overriding()


@pytest.mark.django_db
def test_source_health_rejects_a_manga_id_outside_the_library(library):
    """La sonde force un aller-retour réel vers la source, jamais en
    balayage selon son propre docstring : hors de la bibliothèque de
    l'utilisateur, rien ne justifie de la déclencher — sans ce garde,
    n'importe quel id Suwayomi arbitraire pourrait être sondé en boucle."""
    client, *_ = library
    res = client.get(
        reverse("api_library_source_health"), {"external_id": "suwayomi:1:99999"}
    )
    assert res.status_code == 404


TARGET = "suwayomi:111:80"


@pytest.fixture
def migratable(library):
    """L'œuvre morte a 3 chapitres lus ; la cible n'en a que 2 en commun.
    Le chapitre 3 n'a PAS d'équivalent : c'est lui qui prouve que ce qui ne
    s'apparie pas est listé plutôt que perdu en silence."""
    from animetix.models import MangaChapter, MangaReadingProgress

    client, user, _live, dead = library
    for number in (1.0, 2.0, 3.0):
        chapter = MangaChapter.objects.create(manga=dead, number=number)
        MangaReadingProgress.objects.create(
            user=user,
            chapter=chapter,
            last_page_read=int(number) * 10,
            is_read=True,
            is_bookmarked=(number == 2.0),
        )
    target = MediaItem.objects.create(
        external_id=TARGET, media_type="Manga", title="Berserk (MangaDex)"
    )
    for number in (1.0, 2.0):
        MangaChapter.objects.create(manga=target, number=number)
    return client, user, dead, target


def _migrate(client, source, target):
    return client.post(
        reverse("api_library_migrate"),
        {"from_external_id": source, "to_external_id": target},
        format="json",
    )


@pytest.mark.django_db
def test_migrate_requires_authentication():
    res = APIClient().post(
        reverse("api_library_migrate"),
        {"from_external_id": DEAD, "to_external_id": TARGET},
        format="json",
    )
    assert res.status_code in (401, 403)


@pytest.mark.django_db
def test_migrate_carries_progress_matched_by_chapter_number(migratable):
    from animetix.models import MangaReadingProgress

    client, user, _dead, target = migratable

    res = _migrate(client, DEAD, TARGET)

    assert res.status_code == 200
    assert res.json()["matched"] == 2
    rows = MangaReadingProgress.objects.filter(user=user, chapter__manga=target)
    assert {(r.chapter.number, r.last_page_read, r.is_bookmarked) for r in rows} == {
        (1.0, 10, False),
        (2.0, 20, True),
    }


@pytest.mark.django_db
def test_migrate_lists_the_chapters_it_could_not_carry(migratable):
    """Le chapitre 3 n'existe pas chez la cible. Sans cette liste, sa
    progression disparaîtrait pendant que l'écran annoncerait une réussite."""
    client, *_ = migratable

    assert _migrate(client, DEAD, TARGET).json()["unmatched"] == [3.0]


@pytest.mark.django_db
def test_migrate_moves_the_favourite_its_categories_and_its_trackers(migratable):
    """Le nom du test est une promesse : il doit couvrir les trackers, pas
    seulement le favori et la catégorie. Deux cas distincts sont nécessaires
    pour que `exclude(tracker__in=existing)` ne soit pas du code décoratif :
    un lien SANS équivalent côté cible (doit être déplacé), et un lien AVEC
    un équivalent côté cible (ne doit être ni dupliqué — l'`unique_together`
    lèverait — ni écrasé par la valeur de la source)."""
    from animetix.models import FavoriteManga, MangaCategory, MangaTrackerLink

    client, user, dead, target = migratable
    favorite = FavoriteManga.objects.get(user=user, manga=dead)
    category = MangaCategory.objects.create(user=user, name="En cours", position=0)
    category.favorites.add(favorite)
    # Sans équivalent côté cible : doit migrer vers `target`.
    MangaTrackerLink.objects.create(
        user=user, manga=dead, tracker="myanimelist", remote_id="dead-mal"
    )
    # Avec équivalent côté cible : la valeur de la cible doit survivre, et
    # celle de la source doit disparaître plutôt que de créer un doublon
    # interdit par `unique_together ("user", "manga", "tracker")`.
    target_link = MangaTrackerLink.objects.create(
        user=user, manga=target, tracker="anilist", remote_id="target-anilist"
    )
    MangaTrackerLink.objects.create(
        user=user, manga=dead, tracker="anilist", remote_id="dead-anilist"
    )

    _migrate(client, DEAD, TARGET)

    assert not FavoriteManga.objects.filter(user=user, manga=dead).exists()
    moved = FavoriteManga.objects.get(user=user, manga=target)
    assert moved.status == "reading"
    assert list(category.favorites.all()) == [moved]

    mal_link = MangaTrackerLink.objects.get(user=user, tracker="myanimelist")
    assert mal_link.manga == target
    assert mal_link.remote_id == "dead-mal"

    target_link.refresh_from_db()
    assert target_link.manga == target
    assert target_link.remote_id == "target-anilist"
    # Le lien de la source n'est ni écrasé ni supprimé : sans équivalent
    # possible côté cible (déjà pris), il reste attaché à `dead`, comme le
    # `MediaItem` d'origine (règle 3 : rien ne disparaît en silence).
    dead_link = MangaTrackerLink.objects.get(user=user, manga=dead, tracker="anilist")
    assert dead_link.remote_id == "dead-anilist"
    assert MangaTrackerLink.objects.filter(user=user, tracker="anilist").count() == 2


@pytest.mark.django_db
def test_migrate_keeps_the_original_work_out_of_the_library_but_in_the_database(
    migratable,
):
    """Deux sources ne découpent pas forcément une œuvre pareil : une migration
    peut perdre de la progression, et on ne le sait qu'après. Supprimer la
    trace d'origine rendrait ça irréversible."""
    client, _user, dead, _target = migratable

    _migrate(client, DEAD, TARGET)

    assert MediaItem.objects.filter(external_id=DEAD).exists()
    assert dead.chapters.count() == 3


@pytest.mark.django_db
def test_migrate_merges_without_ever_moving_a_value_backwards(migratable):
    """La cible est DÉJÀ en bibliothèque et plus avancée que la source :
    migrer ne doit pas ramener sa progression en arrière. Couvre les DEUX
    valeurs qui ne doivent jamais reculer : `last_page_read` (fusionné par
    `apply_chapter_progress`) ET `last_read_chapter` (fusionné par la vue
    elle-même) — deux `max()` distincts sur ce chemin, donc deux garanties
    à prouver séparément."""
    from animetix.models import FavoriteManga, MangaChapter, MangaReadingProgress

    client, user, dead, target = migratable
    favorite = FavoriteManga.objects.get(user=user, manga=dead)
    favorite.last_read_chapter = 1.0
    favorite.save(update_fields=["last_read_chapter"])
    FavoriteManga.objects.create(
        user=user, manga=target, status="completed", last_read_chapter=3.0
    )
    chapter = MangaChapter.objects.get(manga=target, number=1.0)
    MangaReadingProgress.objects.create(
        user=user, chapter=chapter, last_page_read=99, is_read=True, is_bookmarked=True
    )

    res = _migrate(client, DEAD, TARGET)

    assert res.status_code == 200
    assert FavoriteManga.objects.filter(user=user, manga=target).count() == 1
    row = MangaReadingProgress.objects.get(user=user, chapter=chapter)
    assert (row.last_page_read, row.is_bookmarked) == (99, True)
    moved = FavoriteManga.objects.get(user=user, manga=target)
    assert moved.last_read_chapter == 3.0


@pytest.mark.django_db
def test_migrate_carries_last_read_chapter_forward_when_the_target_lags(migratable):
    """Symétrique du test précédent : ne pas reculer ne suffit pas à prouver
    que la valeur de la source est effectivement PORTÉE quand elle dépasse
    celle de la cible. La source a une progression, la cible n'a jamais été
    suivie (favori créé par la migration, `last_read_chapter` à son défaut
    0.0) : le résultat doit refléter la source, pas rester bloqué à 0."""
    from animetix.models import FavoriteManga

    client, user, dead, target = migratable
    favorite = FavoriteManga.objects.get(user=user, manga=dead)
    favorite.last_read_chapter = 5.0
    favorite.save(update_fields=["last_read_chapter"])

    res = _migrate(client, DEAD, TARGET)

    assert res.status_code == 200
    moved = FavoriteManga.objects.get(user=user, manga=target)
    assert moved.last_read_chapter == 5.0


@pytest.mark.django_db
def test_migrate_refuses_a_target_without_local_chapters(library):
    """Rien n'est déplacé : migrer vers une œuvre sans chapitres locaux
    disperserait toute la progression sans rien rattacher."""
    from animetix.models import FavoriteManga

    client, user, _live, _dead = library
    MediaItem.objects.create(external_id=TARGET, media_type="Manga", title="Vide")

    res = _migrate(client, DEAD, TARGET)

    assert res.status_code == 400
    assert res.json()["error"] == "target_without_chapters"
    assert FavoriteManga.objects.filter(user=user, manga__external_id=DEAD).exists()


@pytest.mark.django_db
def test_migrate_refuses_the_degenerate_and_the_unknown(library):
    client, *_ = library
    assert _migrate(client, DEAD, DEAD).json()["error"] == "same_work"
    assert (
        _migrate(client, DEAD, "suwayomi:111:404").json()["error"] == "target_missing"
    )
    assert _migrate(client, "tmdb:1234", TARGET).json()["error"] == "not_suwayomi"


@pytest.mark.django_db
def test_migrate_refuses_a_work_not_in_the_library(library):
    """Un id bien formé (`suwayomi:<source>:<manga>`) mais qu'aucun favori
    de cet utilisateur ne porte : distinct de `not_suwayomi` (id malformé)
    et de `target_missing` (c'est ici la SOURCE qui est vérifiée)."""
    client, *_ = library
    res = _migrate(client, "suwayomi:222:5", TARGET)
    assert res.status_code == 400
    assert res.json()["error"] == "not_in_library"


@pytest.mark.django_db
def test_migrate_rejects_a_hostile_body_instead_of_crashing(library):
    """Seule route du lot où du JSON arbitrairement typé atteint
    `_split_external_id` : ailleurs, elle ne reçoit que des query params,
    toujours des chaînes. Un entier est TRUTHY mais n'a pas de `.split()` —
    sans le garde `isinstance`, `(external_id or "").split(":")` laisse
    passer la valeur et lève `AttributeError` (500) au lieu d'un 400
    propre."""
    client, *_ = library
    res = client.post(
        reverse("api_library_migrate"),
        {"from_external_id": 123, "to_external_id": TARGET},
        format="json",
    )
    assert res.status_code == 400
    assert res.json()["error"] == "not_suwayomi"


@pytest.mark.django_db
def test_la_migration_conserve_la_date_d_ajout_a_la_bibliotheque(migratable):
    """Une oeuvre migree n'est pas une oeuvre NOUVELLEMENT ajoutee.

    `FavoriteManga.created_at` est en `auto_now_add`, et la migration cree un
    favori pour la cible : la date repartait donc a « maintenant », et un tri
    « recemment ajoute » faisait remonter en tete une oeuvre suivie depuis des
    mois. Rien ne le signalait -- la migration reussit, la progression est
    portee, seul l'ordre de la bibliotheque ment.

    Subtilite qui rend le correctif non trivial : `auto_now_add=True` IGNORE
    la valeur passee a la creation (Django l'ecrase a l'INSERT), donc la
    reprendre demande une ecriture APRES `get_or_create`, pas un `defaults`.
    """
    from datetime import timedelta

    from animetix.models import FavoriteManga
    from django.utils import timezone

    client, user, dead, target = migratable

    ancienne_date = timezone.now() - timedelta(days=120)
    FavoriteManga.objects.filter(user=user, manga=dead).update(created_at=ancienne_date)

    res = _migrate(client, DEAD, TARGET)
    assert res.status_code == 200

    cible = FavoriteManga.objects.get(user=user, manga=target)
    ecart = abs((cible.created_at - ancienne_date).total_seconds())
    assert ecart < 1, (
        "la date d'ajout doit suivre l'oeuvre : sinon un tri « recemment "
        f"ajoute » la fait remonter (ecart observe : {ecart:.0f} s)"
    )


@pytest.mark.django_db
def test_la_migration_ne_reecrit_pas_la_date_d_une_cible_deja_suivie(migratable):
    """Garde de DIRECTION du test precedent.

    Quand la cible etait DEJA dans la bibliotheque, sa propre date d'ajout est
    la bonne : la migration y verse une progression, elle ne la (re)cree pas.
    Reprendre la date de la source l'antidaterait -- ou la rajeunirait -- sans
    raison.

    Sans ce test, appliquer la reprise inconditionnellement passait au vert :
    mutation faite, `if created` remplace par `if True`, 23 tests verts.
    """
    from datetime import timedelta

    from animetix.models import FavoriteManga
    from django.utils import timezone

    client, user, dead, target = migratable

    date_source = timezone.now() - timedelta(days=200)
    date_cible = timezone.now() - timedelta(days=3)
    FavoriteManga.objects.filter(user=user, manga=dead).update(created_at=date_source)
    FavoriteManga.objects.create(user=user, manga=target)
    FavoriteManga.objects.filter(user=user, manga=target).update(created_at=date_cible)

    assert _migrate(client, DEAD, TARGET).status_code == 200

    cible = FavoriteManga.objects.get(user=user, manga=target)
    assert (
        abs((cible.created_at - date_cible).total_seconds()) < 1
    ), "la date de la cible deja suivie doit rester la sienne"


@pytest.mark.django_db
def test_la_progression_source_est_lue_sous_verrou():
    """Ces lignes sont reecrites par le lecteur a chaque page tournee.

    Lues sans verrou -- et, avant le 2026-09-09, HORS de la transaction --, une
    page tournee entre la lecture et l'ecriture de la migration n'etait pas
    emportee. La perte est recuperable par un retour B->A, mais silencieuse.

    CE QUE CE TEST MESURE, ET CE QU'IL NE MESURE PAS. Il verifie que la
    directive de verrouillage est EMISE, en lisant `query.select_for_update` --
    un attribut reel du queryset, pas un mock. Il ne verifie PAS que la base
    l'honore : le backend SQLite de Django declare
    `has_select_for_update = False` et laisse tomber la directive sans rien
    dire, or les tests tournent sur SQLite et la production sur PostgreSQL.
    Le dire vaut mieux que de laisser croire a une garantie mesuree.
    """
    from animetix.api.core.library_migration import source_progress
    from django.contrib.auth.models import User

    user = User.objects.create_user(username="verrou", password="pw")

    # On n'EVALUE pas le queryset : hors transaction, PostgreSQL refuserait le
    # verrou. On n'inspecte que la requete construite.
    requete = source_progress(user, None)

    assert (
        requete.query.select_for_update is True
    ), "la progression source doit etre verrouillee en lecture"
