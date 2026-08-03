"""File de téléchargement Suwayomi côté serveur."""

from unittest.mock import patch

import pytest
from adapters.persistence.suwayomi_adapter import (
    SuwayomiAdapter,
    SuwayomiUnavailableError,
)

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
