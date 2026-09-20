from unittest.mock import MagicMock, patch

import pytest
from adapters.persistence.django_manga_repository_adapter import (
    DjangoMangaRepositoryAdapter,
)
from adapters.persistence.suwayomi_adapter import SuwayomiAdapter, SuwayomiQueryFailed
from animetix.models import MediaItem
from core.domain.services.manga_service import MangaService


def test_suwayomi_adapter_get_sources():
    adapter = SuwayomiAdapter()

    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {
        "data": {
            "sources": {
                "nodes": [
                    {"id": "1", "name": "MangaDex", "lang": "en"},
                    {"id": "2", "name": "MangaReader", "lang": "fr"},
                ]
            }
        }
    }

    with patch("httpx.Client.post", return_value=mock_response) as mock_post:
        sources = adapter.get_sources()
        assert len(sources) == 2
        assert sources[0]["name"] == "MangaDex"
        assert sources[1]["id"] == "2"
        mock_post.assert_called_once()


def test_suwayomi_adapter_search_manga():
    adapter = SuwayomiAdapter()

    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {
        "data": {
            "fetchSourceManga": {
                "mangas": [
                    {
                        "id": "suwayomi-manga-1",
                        "title": "One Piece",
                        "thumbnailUrl": "http://image.png",
                    }
                ]
            }
        }
    }

    with patch("httpx.Client.post", return_value=mock_response) as mock_post:
        result = adapter.search_manga("1", "One Piece")
        # Nouveau format paginé : {"mangas": [...], "hasNextPage": bool}
        assert result["hasNextPage"] is False
        assert len(result["mangas"]) == 1
        assert result["mangas"][0]["title"] == "One Piece"
        mock_post.assert_called_once()


def test_suwayomi_adapter_get_manga_details():
    adapter = SuwayomiAdapter()

    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {
        "data": {
            "manga": {
                "id": 123,
                "title": "One Piece",
                "description": "Pirates!",
                "thumbnailUrl": "http://image.png",
                "author": "Oda",
                "artist": "Oda",
                "status": "Ongoing",
            }
        }
    }

    with patch("httpx.Client.post", return_value=mock_response) as mock_post:
        details = adapter.get_manga_details("123")
        assert details["title"] == "One Piece"
        assert details["author"] == "Oda"
        mock_post.assert_called_once()


@pytest.mark.django_db
def test_manga_service_suwayomi_sync():
    # Setup mock adapter
    mock_adapter = MagicMock()
    mock_adapter.get_chapters.return_value = [
        {"id": "chapter-100", "name": "Chapter 100", "chapterNumber": 100.0}
    ]
    mock_adapter.get_pages.return_value = [
        "http://localhost:4567/page1.jpg",
        "http://localhost:4567/page2.jpg",
    ]

    service = MangaService(
        manga_repository=DjangoMangaRepositoryAdapter(),
        suwayomi_adapter=mock_adapter,
    )

    # Create a MediaItem
    MediaItem.objects.create(
        external_id="suwayomi:1:123", media_type="Manga", title="Test Suwayomi Manga"
    )

    # Test chapter syncing
    chapters = service.get_chapters("suwayomi:1:123")
    mock_adapter.get_chapters.assert_called_once_with("123")
    assert len(chapters) == 1
    assert chapters[0].title == "Chapter 100"
    assert chapters[0].number == 100.0

    # Test page syncing
    chapter_details = service.get_chapter_details("suwayomi:1:123", 100.0)
    mock_adapter.get_pages.assert_called_once_with("chapter-100")
    pages = list(chapter_details.pages.all())
    assert len(pages) == 2
    assert pages[0].number == 1
    assert "/api/v1/media/Manga/suwayomi-image/?page_url=" in pages[0].image_url


def test_suwayomi_adapter_get_pages_reads_payload_root():
    """Contrat GraphQL réel de Suwayomi v2.3 : ``fetchChapterPages`` prend
    ``chapterId`` (et non ``id``) et expose ``pages`` à la RACINE du payload —
    ``ChapterType`` n'a aucun champ ``pages``. Une requête invalide est rejetée
    à la validation : le lecteur reçoit alors 0 page, sans erreur visible."""
    adapter = SuwayomiAdapter()

    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {
        "data": {
            "fetchChapterPages": {
                "pages": [
                    "/api/v1/manga/50/chapter/1/page/0",
                    "/api/v1/manga/50/chapter/1/page/1",
                ]
            }
        }
    }

    with patch("httpx.Client.post", return_value=mock_response) as mock_post:
        pages = adapter.get_pages("7")

        assert pages == [
            "/api/v1/manga/50/chapter/1/page/0",
            "/api/v1/manga/50/chapter/1/page/1",
        ]
        payload = mock_post.call_args.kwargs["json"]
        assert payload["variables"] == {"chapterId": 7}
        assert "chapterId" in payload["query"]
        # Une seule requête : pas de repli sur un champ inexistant.
        mock_post.assert_called_once()


def test_suwayomi_adapter_update_chapters_read_state_contract():
    """Contrat GraphQL v2.3 : updateChapters(input:{ids, patch:{isRead,lastPageRead}}).
    Les ids sont des Int, et `lastPageRead` n'est envoyé que s'il est fourni."""
    adapter = SuwayomiAdapter()

    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {
        "data": {"updateChapters": {"chapters": [{"id": 7, "isRead": True}]}}
    }

    with patch("httpx.Client.post", return_value=mock_response) as mock_post:
        ok = adapter.update_chapters_read_state(["7"], is_read=True, last_page_read=11)

        assert ok is True
        payload = mock_post.call_args.kwargs["json"]
        assert payload["variables"]["ids"] == [7]
        assert payload["variables"]["patch"] == {"isRead": True, "lastPageRead": 11}
        assert "updateChapters" in payload["query"]
        mock_post.assert_called_once()


def test_suwayomi_adapter_update_chapters_omits_page_when_absent():
    adapter = SuwayomiAdapter()
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {"data": {"updateChapters": {"chapters": []}}}

    with patch("httpx.Client.post", return_value=mock_response) as mock_post:
        adapter.update_chapters_read_state(["7", "8"], is_read=False)

        payload = mock_post.call_args.kwargs["json"]
        assert payload["variables"]["ids"] == [7, 8]
        assert payload["variables"]["patch"] == {"isRead": False}


def test_suwayomi_adapter_get_extensions():
    adapter = SuwayomiAdapter()
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {
        "data": {
            "extensions": {
                "nodes": [
                    {
                        "pkgName": "com.mangadex",
                        "name": "MangaDex",
                        "versionName": "1.4.15",
                        "isInstalled": True,
                        "hasUpdate": False,
                        "lang": "en",
                        "iconUrl": "http://mangadex/icon.png",
                        "isNsfw": False,
                        "isObsolete": False,
                    }
                ]
            }
        }
    }

    with patch("httpx.Client.post", return_value=mock_response) as mock_post:
        exts = adapter.get_extensions()
        assert len(exts) == 1
        assert exts[0]["pkgName"] == "com.mangadex"
        assert exts[0]["isInstalled"] is True
        mock_post.assert_called_once()


def test_suwayomi_adapter_update_extensions():
    adapter = SuwayomiAdapter()
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {
        "data": {
            "updateExtensions": {
                "extensions": [
                    {
                        "pkgName": "com.mangadex",
                        "name": "MangaDex",
                        "isInstalled": True,
                        "hasUpdate": False,
                    }
                ]
            }
        }
    }

    with patch("httpx.Client.post", return_value=mock_response) as mock_post:
        results = adapter.update_extensions(["com.mangadex"], "install")
        assert len(results) == 1
        assert results[0]["pkgName"] == "com.mangadex"
        assert results[0]["isInstalled"] is True

        # Verify post payload
        called_args, called_kwargs = mock_post.call_args
        assert "variables" in called_kwargs["json"]
        assert called_kwargs["json"]["variables"]["ids"] == ["com.mangadex"]
        assert called_kwargs["json"]["variables"]["patch"]["install"] is True


def _post(payload):
    mock = MagicMock()
    mock.status_code = 200
    mock.json.return_value = payload
    return mock


def test_probe_reports_alive_when_the_source_still_serves_chapters():
    adapter = SuwayomiAdapter()
    with patch(
        "httpx.Client.post",
        return_value=_post({"data": {"fetchChapters": {"chapters": [{"id": 1}]}}}),
    ) as mock_post:
        assert adapter.probe_manga_chapters("50") == "alive"

        # C'EST la décision qui fonde toute la sonde : `fetchChapters` est
        # une MUTATION (force un aller-retour vers la source), pas
        # `manga(id){chapters}` (lirait le cache de Suwayomi et déclarerait
        # vivante une source morte depuis des mois). Un mock qui ignore la
        # requête envoyée (`return_value` seul) laisserait passer une
        # régression qui remplacerait la mutation par la lecture de cache.
        assert "fetchChapters" in mock_post.call_args.kwargs["json"]["query"]
        assert mock_post.call_args.kwargs["json"]["variables"] == {"id": 50}


def test_probe_reports_empty_when_the_source_answers_with_nothing():
    """Réponse VALIDE mais vide : la source répond, l'œuvre n'a plus rien."""
    adapter = SuwayomiAdapter()
    with patch(
        "httpx.Client.post",
        return_value=_post({"data": {"fetchChapters": {"chapters": []}}}),
    ) as mock_post:
        assert adapter.probe_manga_chapters("50") == "empty"

        assert "fetchChapters" in mock_post.call_args.kwargs["json"]["query"]


def test_probe_raises_rather_than_calling_a_failed_query_empty():
    """LE test de ce module : une erreur GraphQL ne doit PAS se lire comme
    « cette œuvre n'a plus de chapitres ». Sans la distinction, la détection
    déclarerait morte une source qui a juste eu un hoquet."""
    adapter = SuwayomiAdapter()
    with patch(
        "httpx.Client.post",
        return_value=_post({"errors": [{"message": "boom"}]}),
    ):
        with pytest.raises(SuwayomiQueryFailed):
            adapter.probe_manga_chapters("50")


def test_get_sources_or_raise_still_falls_back_when_extension_field_is_unsupported():
    """Schéma dérivé (`extension` absent) : le PREMIER essai échoue en erreur
    GraphQL, le second (sans le champ enrichi) réussit. Le repli existant de
    `get_sources` doit survivre à l'ajout de la variante `_or_raise` — elle ne
    change QUE le traitement d'un échec qui persiste au second essai."""
    adapter = SuwayomiAdapter()
    responses = [
        _post({"errors": [{"message": "Cannot query field 'extension'"}]}),
        _post(
            {
                "data": {
                    "sources": {
                        "nodes": [{"id": "1", "name": "MangaDex", "lang": "en"}]
                    }
                }
            }
        ),
    ]
    with patch("httpx.Client.post", side_effect=responses) as mock_post:
        sources = adapter.get_sources_or_raise()
        assert sources == [{"id": "1", "name": "MangaDex", "lang": "en", "pkg": None}]
        assert mock_post.call_count == 2


def test_get_sources_or_raise_propagates_a_failure_that_persists():
    """401 après rotation du mot de passe, 502 pendant un démarrage : un
    échec qui persiste au DEUXIÈME essai n'est plus une question de schéma,
    l'exception doit sortir plutôt que de se muer en liste vide muette —
    c'est ce que consomme la détection d'œuvres orphelines."""
    adapter = SuwayomiAdapter()
    with patch(
        "httpx.Client.post",
        return_value=_post({"errors": [{"message": "unauthorized"}]}),
    ):
        with pytest.raises(SuwayomiQueryFailed):
            adapter.get_sources_or_raise()


def test_get_sources_still_returns_an_empty_list_on_query_failure():
    """Contrat INCHANGÉ de `get_sources` (existant, largement appelé) :
    liste vide sur échec de requête persistant, jamais une exception —
    seule `get_sources_or_raise` distingue échec et absence."""
    adapter = SuwayomiAdapter()
    with patch(
        "httpx.Client.post",
        return_value=_post({"errors": [{"message": "boom"}]}),
    ):
        assert adapter.get_sources() == []


def test_get_sources_or_raise_retries_without_extension_when_the_first_answer_is_empty():
    """La branche `else` : le PREMIER essai réussit (pas d'erreur GraphQL) mais
    ne rend PAS de `sources` (clé absente ou `null`) — c'est ce qu'un schéma
    qui ignore silencieusement le champ `extension` peut produire. Le repli
    sans `extension` doit être rejoué, et ses sources rendues. Angle mort noté
    le 2026-09-18 (et mal localisé : c'est ici, pas dans `library_backup`).
    Précision apportée par ce test : une liste `nodes` VIDE n'est pas ce cas —
    c'est « zéro source installée », voir le test suivant."""
    adapter = SuwayomiAdapter()
    responses = [
        _post({"data": {"sources": None}}),
        _post(
            {
                "data": {
                    "sources": {"nodes": [{"id": "7", "name": "Guya", "lang": "en"}]}
                }
            }
        ),
    ]
    with patch("httpx.Client.post", side_effect=responses) as mock_post:
        sources = adapter.get_sources_or_raise()

    assert sources == [{"id": "7", "name": "Guya", "lang": "en", "pkg": None}]
    assert mock_post.call_count == 2
    # Le second essai est bien la requête SANS le champ `extension`.
    second_query = (
        mock_post.call_args_list[1].kwargs.get("json")
        or mock_post.call_args_list[1].args[-1]
    )
    assert "extension" not in str(second_query)


def test_get_sources_or_raise_reads_an_empty_node_list_as_no_source_without_retry():
    """Une réponse saine avec zéro nœud = zéro source installée, pas un schéma
    dérivé : la liste vide sort, sans second essai ni exception."""
    adapter = SuwayomiAdapter()
    with patch(
        "httpx.Client.post", return_value=_post({"data": {"sources": {"nodes": []}}})
    ) as mock_post:
        assert adapter.get_sources_or_raise() == []
    assert mock_post.call_count == 1
