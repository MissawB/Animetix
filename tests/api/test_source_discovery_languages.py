"""Deplier une extension ne sonde QUE ses declinaisons de langue.

C'est ce qui evite les 61 recherches MangaDex a la decouverte initiale : on ne
paie les langues que des extensions reellement ouvertes.
"""

from unittest.mock import MagicMock

import pytest
from animetix.models import MangaSourceBinding, MediaItem
from core.domain.services.source_discovery_service import SourceDiscoveryService

MANGADEX = "eu.kanade.tachiyomi.extension.all.mangadex"
LANGUES = [
    {"id": "md-en", "name": "MangaDex", "lang": "en", "pkg": MANGADEX},
    {"id": "md-fr", "name": "MangaDex", "lang": "fr", "pkg": MANGADEX},
    {"id": "sv-fr", "name": "Scan VF", "lang": "fr", "pkg": "pkg.scanvf"},
]


@pytest.fixture
def manga(db):
    return MediaItem.objects.create(
        external_id="one-piece", media_type="Manga", title="One Piece"
    )


def _service(manga):
    adapter = MagicMock()
    adapter.search_manga.side_effect = lambda source_id, **kw: {
        "mangas": [{"id": f"m-{source_id}", "title": "One Piece"}]
    }
    repository = MagicMock()
    repository.get_manga.return_value = manga
    service = SourceDiscoveryService(
        suwayomi_adapter=adapter, manga_repository=repository
    )
    return service, adapter


@pytest.mark.django_db
def test_deplier_ne_sonde_QUE_l_extension_demandee(manga):
    service, adapter = _service(manga)

    service.discover("one-piece", LANGUES, extension_pkg=MANGADEX)

    sondees = {c.kwargs["source_id"] for c in adapter.search_manga.call_args_list}
    assert sondees == {"md-en", "md-fr"}


@pytest.mark.django_db
def test_deplier_cree_une_liaison_PAR_LANGUE(manga):
    """Deux langues de MangaDex sont deux sources distinctes, avec des
    identifiants et des chapitres differents : il faut une liaison par langue."""
    service, _ = _service(manga)

    service.discover("one-piece", LANGUES, extension_pkg=MANGADEX)

    langues = set(
        MangaSourceBinding.objects.filter(
            manga=manga, extension_pkg=MANGADEX
        ).values_list("lang", flat=True)
    )
    assert langues == {"en", "fr"}


@pytest.mark.django_db
def test_sans_extension_le_comportement_est_inchange(manga):
    service, adapter = _service(manga)

    service.discover("one-piece", LANGUES)

    sondees = {c.kwargs["source_id"] for c in adapter.search_manga.call_args_list}
    assert sondees == {"md-en", "md-fr", "sv-fr"}
