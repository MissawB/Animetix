from unittest.mock import MagicMock

import pytest
from animetix.containers import get_container
from animetix.models import FavoriteManga, MangaChapter, MediaItem, Notification
from animetix.tasks import manga_tasks
from animetix.tasks.manga_tasks import check_manga_updates_task
from core.ports.compute_lifecycle_port import WakeState
from django.contrib.auth.models import User


@pytest.fixture
def test_user(db):
    return User.objects.create_user(username="testuser", password="password")


@pytest.fixture(autouse=True)
def machine_debout(monkeypatch):
    """Par défaut la machine répond déjà : les tests de contenu n'ont pas à
    s'occuper du réveil. Ceux qui le visent remplacent ce double."""
    lifecycle = MagicMock()
    lifecycle.ensure_awake.return_value = WakeState.RUNNING
    lifecycle.peek.return_value = WakeState.RUNNING
    container = get_container()
    container.persistence.suwayomi_lifecycle.override(lifecycle)
    # L'attente réelle dure une minute : la simuler ferait durer la suite
    # autant, sans rien mesurer de plus.
    monkeypatch.setattr(manga_tasks.time, "sleep", lambda _s: None)
    yield lifecycle
    container.persistence.suwayomi_lifecycle.reset_last_overriding()


@pytest.fixture
def mock_suwayomi_adapter():
    """Le double d'adaptateur, ET la remise à zéro des services qui le TIENNENT.

    `source_activation_service` est un Singleton : construit une première fois
    avec le vrai adaptateur, il le garde. Sans ce `reset()`, la tâche partait
    interroger un vrai Suwayomi — mesuré : le test rendait « 5 nouveaux
    chapitres », soit les 6 chapitres réels de l'œuvre 853 moins celui déjà en
    base. Une suite verte sur une machine sans Suwayomi, une suite fausse sur
    une machine qui en fait tourner un.
    """
    mock = MagicMock()
    container = get_container()
    container.persistence.suwayomi_adapter.override(mock)
    container.core.source_activation_service.reset()
    container.core.extension_catalog_service.reset()

    # L'identité, pas `hasattr` : c'est le CÂBLAGE qui est sous test.
    assert container.core.source_activation_service().suwayomi_adapter is mock
    assert container.core.extension_catalog_service().suwayomi_adapter is mock

    yield mock

    container.persistence.suwayomi_adapter.reset_last_overriding()
    container.core.source_activation_service.reset()
    container.core.extension_catalog_service.reset()


def _binding(manga, **over):
    from animetix.models import MangaSourceBinding

    defaults = dict(
        manga=manga,
        source_id="src-1",
        suwayomi_manga_id="853",
        source_name="AnimeSama",
        extension_pkg="pkg.animesama",
        lang="fr",
        matched_title=manga.title,
        chapter_count=None,
        is_active=True,
    )
    defaults.update(over)
    return MangaSourceBinding.objects.create(**defaults)


@pytest.mark.django_db
def test_une_fiche_sans_source_n_INVENTE_pas_de_chapitre(test_user):
    """La tâche fabriquait un chapitre pour toute œuvre hors schéma `suwayomi:`.

    Le commentaire disait « for local testing/CI », mais rien ne gardait la
    branche : en production, toute fiche AniList mise en favori recevait un
    « Chapitre N (Mock) » et une VRAIE notification, toutes les six heures.
    """
    manga = MediaItem.objects.create(
        external_id="128594", media_type="Manga", title="ONE PIECE episode A"
    )
    FavoriteManga.objects.create(user=test_user, manga=manga)
    MangaChapter.objects.create(manga=manga, number=1.0, title="Chapitre 1")

    result = check_manga_updates_task()

    assert "Synced 0 new chapters." in result
    assert not MangaChapter.objects.filter(manga=manga, number=2.0).exists()
    assert not Notification.objects.filter(user=test_user).exists()


@pytest.mark.django_db
def test_suit_la_SOURCE_ACTIVE_d_une_fiche_sans_schema_suwayomi(
    test_user, mock_suwayomi_adapter
):
    """Le cas que l'ancienne tâche ne voyait pas.

    Une fiche AniList lue à travers une liaison n'a pas d'`external_id`
    `suwayomi:` : elle tombait dans la branche qui inventait des chapitres.
    """
    manga = MediaItem.objects.create(
        external_id="116778", media_type="Manga", title="Chainsaw Man"
    )
    FavoriteManga.objects.create(user=test_user, manga=manga)
    _binding(manga)
    MangaChapter.objects.create(
        manga=manga, number=1.0, title="Chapitre 1", external_id="c1"
    )
    mock_suwayomi_adapter.get_chapters.return_value = [
        {"id": "c1", "chapterNumber": 1.0, "name": "Chapitre 1"},
        {"id": "c2", "chapterNumber": 2.0, "name": "Chapitre 2"},
    ]

    result = check_manga_updates_task()

    assert "Synced 1 new chapters." in result
    assert MangaChapter.objects.get(manga=manga, number=2.0).title == "Chapitre 2"
    # La source consultée est celle de la LIAISON, pas l'external_id.
    mock_suwayomi_adapter.get_chapters.assert_called_with("853")
    notif = Notification.objects.get(user=test_user)
    assert "Chainsaw Man" in notif.message
    assert notif.link == "/media/manga/116778/2.0/"


@pytest.mark.django_db
def test_marque_indisponible_ce_que_la_source_active_ne_rend_plus(
    test_user, mock_suwayomi_adapter
):
    """Déléguer à l'activation, c'est hériter de sa rigueur : un chapitre retiré
    par la source est marqué, jamais supprimé — la progression est en cascade."""
    manga = MediaItem.objects.create(
        external_id="116778", media_type="Manga", title="Chainsaw Man"
    )
    FavoriteManga.objects.create(user=test_user, manga=manga)
    _binding(manga)
    MangaChapter.objects.create(
        manga=manga, number=1.0, title="Chapitre 1", external_id="c1"
    )
    MangaChapter.objects.create(
        manga=manga, number=9.0, title="Chapitre 9", external_id="c9"
    )
    mock_suwayomi_adapter.get_chapters.return_value = [
        {"id": "c1", "chapterNumber": 1.0, "name": "Chapitre 1"},
    ]

    check_manga_updates_task()

    assert MangaChapter.objects.get(manga=manga, number=9.0).is_available is False
    assert MangaChapter.objects.get(manga=manga, number=1.0).is_available is True


@pytest.mark.django_db
def test_une_source_MUETTE_ne_vide_pas_la_fiche(test_user, mock_suwayomi_adapter):
    """`get_chapters` avale les erreurs et rend une liste vide : traiter ça comme
    « plus aucun chapitre » viderait une bibliothèque sur une panne passagère."""
    manga = MediaItem.objects.create(
        external_id="116778", media_type="Manga", title="Chainsaw Man"
    )
    FavoriteManga.objects.create(user=test_user, manga=manga)
    _binding(manga)
    MangaChapter.objects.create(
        manga=manga, number=1.0, title="Chapitre 1", external_id="c1"
    )
    mock_suwayomi_adapter.get_chapters.return_value = []

    result = check_manga_updates_task()

    assert "Synced 0 new chapters." in result
    assert MangaChapter.objects.get(manga=manga, number=1.0).is_available is True
    assert not Notification.objects.filter(user=test_user).exists()


@pytest.mark.django_db
def test_suwayomi_manga_updates(test_user, mock_suwayomi_adapter):
    """L'ancien schéma `suwayomi:<source>:<id>`, SANS liaison : les fiches
    ajoutées par l'ancien parcours doivent continuer d'être suivies."""
    manga = MediaItem.objects.create(
        external_id="suwayomi:1:123",
        media_type="Manga",
        title="One Piece",
        metadata={"source_id": "1", "suwayomi_id": "123"},
    )
    FavoriteManga.objects.create(user=test_user, manga=manga)

    mock_suwayomi_adapter.get_chapters.return_value = [
        {"id": "ch1_ext", "chapterNumber": 1.0, "name": "Romance Dawn"}
    ]

    result = check_manga_updates_task()
    assert "Synced 1 new chapters." in result
    mock_suwayomi_adapter.get_chapters.assert_called_with("123")

    chapter = MangaChapter.objects.get(manga=manga, number=1.0)
    assert chapter.title == "Romance Dawn"
    assert chapter.external_id == "ch1_ext"

    notif = Notification.objects.get(user=test_user)
    assert "One Piece" in notif.message
    assert "1.0" in notif.message
    assert notif.link == "/media/manga/suwayomi:1:123/1.0/"

    # Deuxième passage : rien de neuf, donc rien de synchronisé.
    mock_suwayomi_adapter.get_chapters.return_value = [
        {"id": "ch1_ext", "chapterNumber": 1.0, "name": "Romance Dawn"}
    ]
    result = check_manga_updates_task()
    assert "Synced 0 new chapters." in result


@pytest.mark.django_db
def test_reveille_la_machine_AVANT_de_sonder(
    test_user, mock_suwayomi_adapter, machine_debout
):
    """Sans réveil, la tâche sondait une VM endormie et concluait au silence.

    Le réveil vivait dans la couche vue (`resolve_wake_state(request)`) : une
    tâche planifiée, qui n'a pas de requête, n'y avait pas accès.
    """
    manga = MediaItem.objects.create(
        external_id="116778", media_type="Manga", title="Chainsaw Man"
    )
    FavoriteManga.objects.create(user=test_user, manga=manga)
    _binding(manga)
    mock_suwayomi_adapter.get_chapters.return_value = [
        {"id": "c1", "chapterNumber": 1.0, "name": "Chapitre 1"},
    ]

    check_manga_updates_task()

    machine_debout.ensure_awake.assert_called_once()


@pytest.mark.django_db
def test_ne_reveille_RIEN_quand_il_n_y_a_rien_a_faire(test_user, machine_debout):
    """Le cas d'aujourd'hui, et le plus coûteux si on l'ignore.

    Aucune œuvre en favori en production : réveiller la VM toutes les six
    heures pour ne rien faire, c'est payer une machine quatre fois par jour
    pour zéro travail.
    """
    result = check_manga_updates_task()

    assert "Synced 0 new chapters." in result
    machine_debout.ensure_awake.assert_not_called()


@pytest.mark.django_db
def test_attend_que_la_machine_reponde_avant_de_sonder(
    test_user, mock_suwayomi_adapter, machine_debout
):
    """`ensure_awake` ne bloque pas — c'est voulu, une requête HTTP ne dure pas
    une minute. Une tâche de fond doit donc attendre elle-même, sinon elle
    sonde une machine encore en démarrage."""
    manga = MediaItem.objects.create(
        external_id="116778", media_type="Manga", title="Chainsaw Man"
    )
    FavoriteManga.objects.create(user=test_user, manga=manga)
    _binding(manga)
    machine_debout.ensure_awake.return_value = WakeState.STARTING
    machine_debout.peek.side_effect = [
        WakeState.STARTING,
        WakeState.STARTING,
        WakeState.RUNNING,
    ]
    mock_suwayomi_adapter.get_chapters.return_value = [
        {"id": "c1", "chapterNumber": 1.0, "name": "Chapitre 1"},
    ]

    result = check_manga_updates_task()

    assert machine_debout.peek.call_count == 3
    assert "Synced 1 new chapters." in result


@pytest.mark.django_db
def test_travaille_quand_AUCUNE_machine_n_est_pilotee(
    test_user, mock_suwayomi_adapter, machine_debout
):
    """Local et CI : l'adaptateur nul rend toujours `UNREACHABLE`.

    Cet état répond à « dans quel état est la machine ? », pas à « Suwayomi
    est-il joignable ? ». Les confondre ferait renoncer la veille en local,
    Suwayomi fût-il debout juste à côté.
    """
    manga = MediaItem.objects.create(
        external_id="116778", media_type="Manga", title="Chainsaw Man"
    )
    FavoriteManga.objects.create(user=test_user, manga=manga)
    _binding(manga)
    machine_debout.manages_machine.return_value = False
    machine_debout.ensure_awake.return_value = WakeState.UNREACHABLE
    machine_debout.peek.return_value = WakeState.UNREACHABLE
    mock_suwayomi_adapter.get_chapters.return_value = [
        {"id": "c1", "chapterNumber": 1.0, "name": "Chapitre 1"},
    ]

    result = check_manga_updates_task()

    assert "Synced 1 new chapters." in result
    machine_debout.ensure_awake.assert_not_called()


@pytest.mark.django_db
def test_renonce_si_la_machine_ne_se_leve_pas(
    test_user, mock_suwayomi_adapter, machine_debout
):
    """Sonder une machine qui n'est pas là rendrait des listes vides, et
    l'activation marquerait toute la fiche indisponible."""
    manga = MediaItem.objects.create(
        external_id="116778", media_type="Manga", title="Chainsaw Man"
    )
    FavoriteManga.objects.create(user=test_user, manga=manga)
    _binding(manga)
    MangaChapter.objects.create(
        manga=manga, number=1.0, title="Chapitre 1", external_id="c1"
    )
    machine_debout.ensure_awake.return_value = WakeState.UNREACHABLE
    machine_debout.peek.return_value = WakeState.UNREACHABLE

    result = check_manga_updates_task()

    assert "Synced 0 new chapters." in result
    mock_suwayomi_adapter.get_chapters.assert_not_called()
    assert MangaChapter.objects.get(manga=manga, number=1.0).is_available is True


@pytest.mark.django_db
def test_rafraichit_le_catalogue_pendant_que_la_machine_est_DEBOUT(
    test_user, mock_suwayomi_adapter, machine_debout
):
    """Le miroir des extensions vieillit en silence si rien ne le rejoue.

    La veille est le seul moment où la machine est déjà réveillée pour autre
    chose : le rafraîchir ici ne coûte rien de plus. La réveiller EXPRÈS pour ça
    reviendrait à payer une VM toutes les six heures pour une liste que
    personne ne lit.
    """
    from animetix.models import SuwayomiSource

    manga = MediaItem.objects.create(
        external_id="116778", media_type="Manga", title="Chainsaw Man"
    )
    FavoriteManga.objects.create(user=test_user, manga=manga)
    _binding(manga)
    mock_suwayomi_adapter.get_chapters.return_value = [
        {"id": "c1", "chapterNumber": 1.0, "name": "Chapitre 1"},
    ]
    mock_suwayomi_adapter.get_sources.return_value = [
        {"id": "s1", "name": "AnimeSama", "lang": "fr", "pkg": "pkg.animesama"},
    ]
    mock_suwayomi_adapter.get_extensions.return_value = [
        {"pkgName": "pkg.animesama", "name": "AnimeSama", "isInstalled": True},
    ]

    check_manga_updates_task()

    assert SuwayomiSource.objects.filter(source_id="s1").exists()


@pytest.mark.django_db
def test_ne_rafraichit_PAS_le_catalogue_quand_il_n_y_a_rien_a_faire(
    test_user, machine_debout
):
    """Aucun travail, donc aucun réveil, donc aucun rafraîchissement : le
    miroir n'est pas une raison d'allumer une machine."""
    from animetix.models import SuwayomiSource

    check_manga_updates_task()

    assert SuwayomiSource.objects.count() == 0
    machine_debout.ensure_awake.assert_not_called()


@pytest.mark.django_db
def test_un_catalogue_en_ECHEC_n_empeche_pas_la_veille(
    test_user, mock_suwayomi_adapter, machine_debout
):
    """Le miroir est un bonus opportuniste. Le rater ne doit pas priver
    l'utilisateur de ses nouveaux chapitres."""
    manga = MediaItem.objects.create(
        external_id="116778", media_type="Manga", title="Chainsaw Man"
    )
    FavoriteManga.objects.create(user=test_user, manga=manga)
    _binding(manga)
    mock_suwayomi_adapter.get_chapters.return_value = [
        {"id": "c1", "chapterNumber": 1.0, "name": "Chapitre 1"},
    ]
    # Silence de l'amont : le catalogue lève, la veille doit continuer.
    mock_suwayomi_adapter.get_sources.return_value = []

    result = check_manga_updates_task()

    assert "Synced 1 new chapters." in result
