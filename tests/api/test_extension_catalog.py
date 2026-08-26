"""Le miroir local du catalogue Suwayomi.

Ce qui est sous test n'est pas la recopie : c'est qu'un silence de Suwayomi
n'efface RIEN, et que le format servi reste celui dont dépendent quatre écrans.
"""

from unittest.mock import MagicMock

import pytest
from animetix.models import SuwayomiExtension, SuwayomiSource
from core.domain.services.extension_catalog_service import (
    CatalogueVideError,
    ExtensionCatalogService,
)

EXTENSIONS = [
    {
        "pkgName": "pkg.mangadex",
        "name": "MangaDex",
        "versionName": "1.4.7",
        "lang": "all",
        "isInstalled": True,
        "isNsfw": False,
        "isObsolete": False,
        "hasUpdate": False,
    },
    {
        "pkgName": "pkg.animesama",
        "name": "AnimeSama",
        "versionName": "1.2.0",
        "lang": "fr",
        "isInstalled": True,
        "isNsfw": False,
        "isObsolete": False,
        "hasUpdate": True,
    },
]

SOURCES = [
    {"id": "1", "name": "MangaDex", "lang": "fr", "pkg": "pkg.mangadex"},
    {"id": "2", "name": "MangaDex", "lang": "en", "pkg": "pkg.mangadex"},
    {"id": "3", "name": "AnimeSama", "lang": "fr", "pkg": "pkg.animesama"},
]


def _service(sources=None, extensions=None):
    adapter = MagicMock()
    adapter.get_sources.return_value = SOURCES if sources is None else sources
    adapter.get_extensions.return_value = (
        EXTENSIONS if extensions is None else extensions
    )
    return ExtensionCatalogService(suwayomi_adapter=adapter), adapter


@pytest.mark.django_db
def test_ecrit_les_extensions_et_leurs_sources():
    service, _ = _service()

    res = service.refresh()

    assert res == {"extensions": 2, "sources": 3, "retirees": 0}
    mangadex = SuwayomiExtension.objects.get(pkg="pkg.mangadex")
    assert mangadex.name == "MangaDex"
    assert mangadex.version == "1.4.7"
    # L'arête : c'est elle qui permet de ne sonder qu'une source par extension.
    assert set(mangadex.sources.values_list("lang", flat=True)) == {"fr", "en"}
    assert SuwayomiExtension.objects.get(pkg="pkg.animesama").has_update is True


@pytest.mark.django_db
def test_ne_miroite_QUE_les_extensions_installees():
    """`get_extensions` rend tout le dépôt — mesuré : 1376 entrées pour 28
    installées. Les écrire toutes, une par une vers une base distante, dépassait
    dix minutes et se faisait tuer en chemin. Et « les extensions
    téléchargées », ce sont les 28."""
    disponible = {
        "pkgName": "pkg.jamais.installee",
        "name": "Pas installée",
        "isInstalled": False,
    }
    service, _ = _service(extensions=EXTENSIONS + [disponible])

    res = service.refresh()

    assert res["extensions"] == 2
    assert not SuwayomiExtension.objects.filter(pkg="pkg.jamais.installee").exists()


@pytest.mark.django_db
def test_un_silence_de_suwayomi_n_EFFACE_pas_le_miroir():
    """`get_sources` avale les erreurs de requête et rend une liste vide : un
    serveur en erreur ne se distingue pas de « zéro extension installée »."""
    service, _ = _service()
    service.refresh()
    assert SuwayomiSource.objects.count() == 3

    muet, _ = _service(sources=[])
    with pytest.raises(CatalogueVideError):
        muet.refresh()

    assert SuwayomiSource.objects.count() == 3


@pytest.mark.django_db
def test_retire_les_sources_que_l_amont_ne_porte_plus():
    service, _ = _service()
    service.refresh()

    reduit, _ = _service(sources=SOURCES[:1])
    res = reduit.refresh()

    assert res["sources"] == 1
    assert res["retirees"] == 2
    assert set(SuwayomiSource.objects.values_list("source_id", flat=True)) == {"1"}


@pytest.mark.django_db
def test_une_source_SANS_extension_reste_au_miroir():
    """Suwayomi ne rattache pas toujours une source à une extension. La jeter
    la ferait disparaître de l'explorateur."""
    service, _ = _service(
        sources=[{"id": "9", "name": "Source locale", "lang": "fr", "pkg": None}]
    )

    service.refresh()

    orpheline = SuwayomiSource.objects.get(source_id="9")
    assert orpheline.extension is None
    assert orpheline.name == "Source locale"


@pytest.mark.django_db
def test_le_rafraichissement_ne_touche_PAS_aux_icones():
    """Les logos sont capturés à part, pendant la découverte. Un
    rafraîchissement de métadonnées qui les écraserait obligerait à les
    re-télécharger — un réveil de VM pour une donnée qu'on avait."""
    SuwayomiExtension.objects.create(
        pkg="pkg.mangadex", icon=b"\x89PNG-faux", icon_content_type="image/png"
    )
    service, _ = _service()

    service.refresh()

    garde = SuwayomiExtension.objects.get(pkg="pkg.mangadex")
    assert bytes(garde.icon) == b"\x89PNG-faux"
    assert garde.name == "MangaDex"  # les métadonnées, elles, sont bien écrites


@pytest.mark.django_db
def test_sert_le_format_PLAT_attendu_par_les_ecrans():
    """Quatre écrans lisent `{id, name, lang, pkg}`. Le miroir change la
    provenance, pas le contrat."""
    service, _ = _service()
    service.refresh()

    servi = ExtensionCatalogService.sources()

    assert len(servi) == 3
    assert set(servi[0]) == {"id", "name", "lang", "pkg"}
    par_id = {s["id"]: s for s in servi}
    assert par_id["3"] == {
        "id": "3",
        "name": "AnimeSama",
        "lang": "fr",
        "pkg": "pkg.animesama",
    }


@pytest.mark.django_db
def test_un_miroir_vide_se_distingue_d_un_suwayomi_vide():
    """Sans date, « le cache n'a rien » se lirait comme « Suwayomi n'a rien »,
    et l'explorateur annoncerait zéro source au lieu de se remplir."""
    assert ExtensionCatalogService.last_synced() is None

    service, _ = _service()
    service.refresh()

    assert ExtensionCatalogService.last_synced() is not None


@pytest.mark.django_db
def test_lire_le_miroir_ne_touche_JAMAIS_suwayomi():
    """La promesse entière de ce cache."""
    service, adapter = _service()
    service.refresh()
    adapter.reset_mock()

    ExtensionCatalogService.sources()
    ExtensionCatalogService.last_synced()

    adapter.get_sources.assert_not_called()
    adapter.get_extensions.assert_not_called()
