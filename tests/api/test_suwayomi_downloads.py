"""File de téléchargement Suwayomi côté serveur."""

from unittest.mock import MagicMock, patch

import pytest
from adapters.persistence.suwayomi_adapter import (
    SuwayomiAdapter,
    SuwayomiUnavailableError,
)
from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework.test import APIClient

STATUS_STOPPED = {"state": "STOPPED", "queue": []}
STATUS_STARTED = {
    "state": "STARTED",
    "queue": [
        {
            "position": 0,
            "progress": 0.25,
            "state": "DOWNLOADING",
            "tries": 0,
            "chapter": {"id": 20, "name": "Chapitre 20", "chapterNumber": 20.0},
            "manga": {"id": 50, "title": "Naruto"},
        }
    ],
}


def test_enqueue_downloads_also_starts_the_downloader():
    """Empiler ne suffit pas : vérifié sur l'instance réelle, `downloadStatus.state`
    reste `STOPPED` après `enqueueChapterDownloads`. Sans `startDownloader`, la
    fonctionnalité n'a AUCUN effet visible — et rien ne le signalerait."""
    adapter = SuwayomiAdapter()
    calls = []

    def fake_query(query, variables=None):
        calls.append((query, variables))
        if "enqueueChapterDownloads" in query:
            return {"enqueueChapterDownloads": {"downloadStatus": STATUS_STOPPED}}
        return {"startDownloader": {"downloadStatus": STATUS_STARTED}}

    with patch.object(adapter, "_query", side_effect=fake_query):
        result = adapter.enqueue_downloads([20, 21])

    assert len(calls) == 2
    assert "enqueueChapterDownloads" in calls[0][0]
    assert calls[0][1] == {"ids": [20, 21]}
    assert "startDownloader" in calls[1][0]
    # Le statut rendu est celui d'APRÈS le démarrage : celui de l'empilement
    # annonce encore STOPPED et ferait afficher une file à l'arrêt.
    assert result == STATUS_STARTED


def test_enqueue_refuses_to_pretend_when_nothing_was_enqueued():
    """`_query` rend `{}` sur erreur GraphQL ET sur toute exception
    non-transport (dont `raise_for_status`). Si l'empilement a échoué, démarrer
    quand même le téléchargeur rendrait un 200 avec un statut plausible alors
    que RIEN n'est empilé : un succès simulé, que la conception interdit. Ce
    test rougit si l'on remet un `self._query(enqueue, ...)` dont le résultat
    est jeté."""
    adapter = SuwayomiAdapter()
    calls = []

    def fake_query(query, variables=None):
        calls.append(query)
        if "enqueueChapterDownloads" in query:
            return {}
        return {"startDownloader": {"downloadStatus": STATUS_STARTED}}

    with patch.object(adapter, "_query", side_effect=fake_query):
        with pytest.raises(SuwayomiUnavailableError):
            adapter.enqueue_downloads([20])

    # Et surtout : le téléchargeur n'a PAS été démarré derrière un empilement raté.
    assert len(calls) == 1
    assert "enqueueChapterDownloads" in calls[0]


def test_get_download_status_returns_the_queue():
    adapter = SuwayomiAdapter()
    with patch.object(
        adapter, "_query", return_value={"downloadStatus": STATUS_STARTED}
    ):
        assert adapter.get_download_status() == STATUS_STARTED


def test_stop_downloader_returns_the_status():
    adapter = SuwayomiAdapter()
    with patch.object(
        adapter,
        "_query",
        return_value={"stopDownloader": {"downloadStatus": STATUS_STOPPED}},
    ):
        assert adapter.stop_downloader() == STATUS_STOPPED


def test_empty_payload_yields_a_safe_default():
    """`_query` rend `{}` quand Suwayomi répond des erreurs GraphQL. Les méthodes
    doivent alors rendre une file vide plutôt que de lever un KeyError."""
    adapter = SuwayomiAdapter()
    with patch.object(adapter, "_query", return_value={}):
        assert adapter.get_download_status() == {"state": "STOPPED", "queue": []}


def test_transport_error_propagates():
    adapter = SuwayomiAdapter()
    with patch.object(adapter, "_query", side_effect=SuwayomiUnavailableError("boom")):
        with pytest.raises(SuwayomiUnavailableError):
            adapter.get_download_status()


def test_empty_status_is_not_shared_between_calls():
    """Le statut vide par défaut doit être un objet NEUF à chaque appel.

    `dict(self._EMPTY_STATUS)` ne copierait que le premier niveau : la clé
    `queue` resterait la MÊME liste, partagée par toutes les instances et
    tous les appels, pour la durée du process. Un appelant qui mute le
    résultat en place (au lieu de le remplacer) contaminerait alors tous les
    statuts vides rendus ensuite. Ce test doit rougir si l'on revient à un
    attribut de classe copié en surface."""
    adapter = SuwayomiAdapter()
    with patch.object(adapter, "_query", return_value={}):
        first = adapter.get_download_status()
        first["queue"].append("poison")

        second = adapter.get_download_status()

    assert second == {"state": "STOPPED", "queue": []}


MEDIA_ID = "suwayomi:5104384223103778991:50"
# Les ids ne coïncident JAMAIS avec les numéros affichés : en production rien
# ne garantit cette égalité, et un test où id == chapterNumber ne prouverait
# pas la traduction numéro -> id (un bug qui empilerait les numéros reçus tels
# quels passerait quand même).
CHAPTERS = [
    {"id": 501, "name": "Chapitre 20", "chapterNumber": 20.0},
    {"id": 502, "name": "Chapitre 21", "chapterNumber": 21.0},
    {"id": 503, "name": "Chapitre 12.5", "chapterNumber": 12.5},
    {"id": 504, "name": "Oneshot", "chapterNumber": None},
]


@pytest.fixture
def adapter(monkeypatch):
    """Remplace l'adaptateur injecté par un double, sans toucher au conteneur."""
    from animetix.api.core import suwayomi_downloads

    fake = MagicMock()
    fake.get_chapters.return_value = CHAPTERS
    fake.enqueue_downloads.return_value = STATUS_STARTED
    fake.get_download_status.return_value = STATUS_STARTED
    fake.stop_downloader.return_value = STATUS_STOPPED
    monkeypatch.setattr(suwayomi_downloads, "_adapter", lambda: fake)
    return fake


@pytest.fixture
def auth_client(db):
    # `is_staff` : depuis le passage en ligne, l'écriture sur la file est
    # réservée au propriétaire — la file est PARTAGÉE par tout le site, puisque
    # Suwayomi est mono-utilisateur (cf. tests/api/test_suwayomi_permissions.py).
    user = get_user_model().objects.create_user(
        username="lecteur", password="x", is_staff=True
    )
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.mark.django_db
def test_enqueue_resolves_numbers_to_suwayomi_ids(adapter, auth_client):
    """Le client envoie des NUMÉROS ; les ids Suwayomi sont résolus ici. Les ids
    de `CHAPTERS` (501, 502) ne coïncident jamais avec les numéros (20, 21) :
    ce test échoue si l'implémentation empile les numéros reçus tels quels au
    lieu des ids résolus."""
    res = auth_client.post(
        reverse("api_suwayomi_downloads"),
        {"media_id": MEDIA_ID, "chapter_numbers": [20, 21]},
        format="json",
    )

    assert res.status_code == 200
    adapter.get_chapters.assert_called_once_with("50")
    adapter.enqueue_downloads.assert_called_once_with([501, 502])
    assert res.json()["state"] == "STARTED"


@pytest.mark.django_db
def test_enqueue_resolves_decimal_chapter_numbers(adapter, auth_client):
    """Les numéros décimaux (12.5) sont courants en manga : même chemin de
    résolution que les entiers, verrouillé séparément."""
    res = auth_client.post(
        reverse("api_suwayomi_downloads"),
        {"media_id": MEDIA_ID, "chapter_numbers": [12.5]},
        format="json",
    )

    assert res.status_code == 200
    adapter.enqueue_downloads.assert_called_once_with([503])


@pytest.mark.django_db
def test_enqueue_ignores_a_chapter_with_no_number_without_crashing(
    adapter, auth_client
):
    """`CHAPTERS` contient un chapitre à `chapterNumber: None` (oneshot/extra,
    cas réel et fréquent côté Suwayomi). Il ne doit ni faire planter la
    résolution des autres chapitres, ni renvoyer un 500."""
    res = auth_client.post(
        reverse("api_suwayomi_downloads"),
        {"media_id": MEDIA_ID, "chapter_numbers": [20]},
        format="json",
    )

    assert res.status_code == 200
    adapter.enqueue_downloads.assert_called_once_with([501])


@pytest.mark.django_db
def test_enqueue_ignores_a_number_with_no_matching_chapter(adapter, auth_client):
    """Une liste de chapitres peut bouger côté source entre l'affichage et le
    clic : un numéro orphelin ne doit pas faire échouer tout le lot."""
    res = auth_client.post(
        reverse("api_suwayomi_downloads"),
        {"media_id": MEDIA_ID, "chapter_numbers": [20, 999]},
        format="json",
    )

    assert res.status_code == 200
    adapter.enqueue_downloads.assert_called_once_with([501])


@pytest.mark.django_db
def test_enqueue_rejects_a_batch_that_resolves_to_nothing(adapter, auth_client):
    res = auth_client.post(
        reverse("api_suwayomi_downloads"),
        {"media_id": MEDIA_ID, "chapter_numbers": [998, 999]},
        format="json",
    )

    assert res.status_code == 400
    adapter.enqueue_downloads.assert_not_called()


@pytest.mark.django_db
def test_enqueue_rejects_an_empty_list(adapter, auth_client):
    res = auth_client.post(
        reverse("api_suwayomi_downloads"),
        {"media_id": MEDIA_ID, "chapter_numbers": []},
        format="json",
    )
    assert res.status_code == 400


@pytest.mark.django_db
def test_enqueue_rejects_a_non_suwayomi_media_id(adapter, auth_client):
    """La fonctionnalité n'a pas de sens pour une œuvre venue d'ailleurs."""
    res = auth_client.post(
        reverse("api_suwayomi_downloads"),
        {"media_id": "anilist:12345", "chapter_numbers": [1]},
        format="json",
    )
    assert res.status_code == 400
    adapter.get_chapters.assert_not_called()


@pytest.mark.django_db
def test_enqueue_refuses_an_anonymous_visitor_with_a_useful_message(adapter):
    """Le texte générique de DRF (« Informations d'authentification non
    fournies. ») ne dit pas quoi faire : ce test échoue si l'implémentation
    retombe dessus en s'appuyant sur `IsAuthenticated`."""
    res = APIClient().post(
        reverse("api_suwayomi_downloads"),
        {"media_id": MEDIA_ID, "chapter_numbers": [20]},
        format="json",
    )
    assert res.status_code == 403
    assert "Connecte-toi" in res.json()["message"]
    adapter.enqueue_downloads.assert_not_called()


@pytest.mark.django_db
def test_status_is_readable_without_a_session(adapter):
    """La lecture est publique : c'est elle qui pilote la disponibilité du bouton
    côté client, y compris pour un visiteur anonyme."""
    res = APIClient().get(reverse("api_suwayomi_downloads"))
    assert res.status_code == 200
    assert res.json()["queue"][0]["chapter"]["name"] == "Chapitre 20"


@pytest.mark.django_db
def test_stop_refuses_an_anonymous_visitor(adapter):
    res = APIClient().post(reverse("api_suwayomi_downloads_stop"))
    assert res.status_code == 403
    assert "Connecte-toi" in res.json()["message"]
    adapter.stop_downloader.assert_not_called()


@pytest.mark.django_db
def test_stop_returns_the_stopped_status(adapter, auth_client):
    res = auth_client.post(reverse("api_suwayomi_downloads_stop"))
    assert res.status_code == 200
    assert res.json()["state"] == "STOPPED"


@pytest.mark.django_db
def test_unreachable_suwayomi_yields_503_on_status(adapter):
    adapter.get_download_status.side_effect = SuwayomiUnavailableError("down")
    res = APIClient().get(reverse("api_suwayomi_downloads"))
    assert res.status_code == 503
    assert res.json()["error"] == "suwayomi_unreachable"


@pytest.mark.django_db
def test_unreachable_suwayomi_yields_503_on_enqueue(adapter, auth_client):
    adapter.get_chapters.side_effect = SuwayomiUnavailableError("down")
    res = auth_client.post(
        reverse("api_suwayomi_downloads"),
        {"media_id": MEDIA_ID, "chapter_numbers": [20]},
        format="json",
    )
    assert res.status_code == 503


@pytest.mark.django_db
def test_unreachable_suwayomi_yields_503_on_stop(adapter, auth_client):
    """Troisième et dernière route : la conception exige le MÊME 503 partout,
    sinon l'arrêt échouerait en 500 opaque là où la lecture dit clairement que
    Suwayomi est injoignable."""
    adapter.stop_downloader.side_effect = SuwayomiUnavailableError("down")
    res = auth_client.post(reverse("api_suwayomi_downloads_stop"))
    assert res.status_code == 503
    assert res.json()["error"] == "suwayomi_unreachable"


def test_status_reads_are_exempt_from_daily_caps_but_not_from_bursts():
    """La GET est sondée en boucle : soumise aux plafonds JOURNALIERS globaux
    (`user 1000/day`, `anon 100/day`) elle épuiserait le quota de TOUTE l'API
    en moins d'une heure, et le 429 s'afficherait en « Suwayomi est
    injoignable ». Mais un tableau vide ôterait AUSSI les anti-rafales par
    minute sur une route `AllowAny` qui appelle Suwayomi en GraphQL à chaque
    requête — précisément le raccourci que `throttles.py` documente comme
    ayant déjà coûté cher. Ce test doit rougir si l'exemption redevient `[]` :
    on vérifie donc la présence des scopes `*_burst`, pas seulement l'absence
    des scopes journaliers."""
    from animetix.api.core.suwayomi_downloads import SuwayomiDownloadsView
    from rest_framework.test import APIRequestFactory

    view = SuwayomiDownloadsView()
    factory = APIRequestFactory()

    view.request = factory.get("/")
    get_scopes = {t.scope for t in view.get_throttles()}
    # Les plafonds journaliers ont bien disparu...
    assert "anon" not in get_scopes
    assert "user" not in get_scopes
    # ...mais les anti-rafales par minute sont toujours là : un retour à `[]`
    # viderait cet ensemble et ferait rougir l'assertion suivante.
    assert get_scopes == {"anon_burst", "user_burst"}

    view.request = factory.post("/")
    post_scopes = {t.scope for t in view.get_throttles()}
    assert "anon" in post_scopes
    assert "user" in post_scopes
