"""Découverte des sources d'une fiche.

Aucun appel réseau : l'adaptateur Suwayomi est doublé. Ce qui est vérifié ici
est le COMPORTEMENT de l'éventail — plafond, pannes partielles, refus de
deviner — pas la capacité à joindre un serveur.
"""

from unittest.mock import MagicMock

import pytest
from animetix.models import MangaSourceBinding, MediaItem
from core.domain.services.source_discovery_service import (
    SourceDiscoveryService,
    TooManySourcesError,
)

SOURCES = [
    {
        "id": "111",
        "name": "Scan VF",
        "lang": "fr",
        "pkg": "eu.kanade.tachiyomi.extension.fr.scanvf",
    },
    {
        "id": "222",
        "name": "Mangakawaii",
        "lang": "fr",
        "pkg": "eu.kanade.tachiyomi.extension.fr.mangakawaii",
    },
]


@pytest.fixture
def manga(db):
    return MediaItem.objects.create(
        external_id="one-piece",
        media_type="Manga",
        title="One Piece",
        alternative_titles=["Wan Pisu"],
    )


def _service(search_results, repo_manga):
    adapter = MagicMock()
    adapter.search_manga.side_effect = lambda source_id, **kw: search_results[source_id]
    repository = MagicMock()
    repository.get_manga.return_value = repo_manga
    return (
        SourceDiscoveryService(suwayomi_adapter=adapter, manga_repository=repository),
        adapter,
    )


@pytest.mark.django_db
def test_une_correspondance_exacte_cree_une_liaison(manga):
    service, _ = _service(
        {
            "111": {"mangas": [{"id": "42", "title": "One Piece"}]},
            "222": {"mangas": []},
        },
        manga,
    )

    result = service.discover("one-piece", SOURCES)

    assert len(result["bindings"]) == 1
    binding = MangaSourceBinding.objects.get(manga=manga, source_id="111")
    assert binding.suwayomi_manga_id == "42"
    assert binding.source_name == "Scan VF"
    assert binding.lang == "fr"
    assert binding.matched_title == "One Piece"


@pytest.mark.django_db
def test_une_correspondance_approximative_ne_cree_RIEN(manga):
    """Elle part en suggestion. Persister ici lierait la fiche a une autre
    oeuvre sans que personne ne le voie."""
    service, _ = _service(
        {
            "111": {
                "mangas": [{"id": "99", "title": "One Piece Digital Colored Comics"}]
            },
            "222": {"mangas": []},
        },
        manga,
    )

    result = service.discover("one-piece", SOURCES)

    assert result["bindings"] == []
    assert len(result["suggestions"]) == 1
    assert (
        result["suggestions"][0]["matched_title"] == "One Piece Digital Colored Comics"
    )
    assert MangaSourceBinding.objects.count() == 0


@pytest.mark.django_db
def test_un_titre_alternatif_suffit(manga):
    service, _ = _service(
        {"111": {"mangas": [{"id": "42", "title": "Wan Pisu"}]}, "222": {"mangas": []}},
        manga,
    )

    result = service.discover("one-piece", SOURCES)

    assert len(result["bindings"]) == 1


@pytest.mark.django_db
def test_une_source_en_panne_n_emporte_pas_les_autres(manga):
    """Une decouverte partielle est un RESULTAT, pas un echec — et les sources
    muettes sont nommees, pas tues."""

    def search(source_id, **kwargs):
        if source_id == "111":
            raise RuntimeError("connexion refusee")
        return {"mangas": [{"id": "7", "title": "One Piece"}]}

    adapter = MagicMock()
    adapter.search_manga.side_effect = search
    repository = MagicMock()
    repository.get_manga.return_value = manga
    service = SourceDiscoveryService(
        suwayomi_adapter=adapter, manga_repository=repository
    )

    result = service.discover("one-piece", SOURCES)

    assert len(result["bindings"]) == 1
    assert result["bindings"][0]["source_id"] == "222"
    assert [u["source_id"] for u in result["unreachable"]] == ["111"]


@pytest.mark.django_db
def test_au_dela_du_plafond_la_demande_est_refusee(manga):
    """Sans plafond, rien n'empeche un client de demander 106 sources et de
    faire payer la machine."""
    service, adapter = _service({}, manga)
    trop = [dict(SOURCES[0], id=str(i)) for i in range(41)]

    with pytest.raises(TooManySourcesError):
        service.discover("one-piece", trop)

    adapter.search_manga.assert_not_called()


@pytest.mark.django_db
def test_relancer_la_decouverte_ne_duplique_pas(manga):
    service, _ = _service(
        {
            "111": {"mangas": [{"id": "42", "title": "One Piece"}]},
            "222": {"mangas": []},
        },
        manga,
    )

    service.discover("one-piece", SOURCES)
    service.discover("one-piece", SOURCES)

    assert MangaSourceBinding.objects.filter(manga=manga, source_id="111").count() == 1


@pytest.mark.django_db
def test_une_fiche_inconnue_ne_cherche_rien(db):
    service, adapter = _service({}, None)

    result = service.discover("fiche-absente", SOURCES)

    assert result["bindings"] == []
    adapter.search_manga.assert_not_called()


@pytest.mark.django_db
def test_un_titre_alternatif_sert_de_REQUETE_quand_le_principal_ne_rend_rien(manga):
    """Le cas qui vaut la fonctionnalite pour un site francophone : les sources
    FR indexent le titre francais, le catalogue porte le romaji."""
    appels = []

    def search(source_id, **kwargs):
        appels.append(kwargs.get("query"))
        if kwargs.get("query") == "Wan Pisu":
            return {"mangas": [{"id": "42", "title": "Wan Pisu"}]}
        return {"mangas": []}

    adapter = MagicMock()
    adapter.search_manga.side_effect = search
    repository = MagicMock()
    repository.get_manga.return_value = manga
    service = SourceDiscoveryService(
        suwayomi_adapter=adapter, manga_repository=repository
    )

    result = service.discover("one-piece", SOURCES[:1])

    assert "One Piece" in appels and "Wan Pisu" in appels
    assert len(result["bindings"]) == 1


@pytest.mark.django_db
def test_le_repli_se_declenche_sur_du_BRUIT_pas_seulement_sur_le_vide(manga):
    """Le cas qui justifiait le repli est celui qui echouait.

    Les moteurs des sources rendent rarement zero resultat : chercher
    « Shingeki no Kyojin » sur une source francaise rend du BRUIT, donc non
    vide. S'arreter la n'essayait jamais « L'Attaque des Titans ».
    """
    appels = []

    def search(source_id, **kwargs):
        appels.append(kwargs.get("query"))
        if kwargs.get("query") == "Wan Pisu":
            return {"mangas": [{"id": "42", "title": "Wan Pisu"}]}
        return {"mangas": [{"id": "99", "title": "Autre Oeuvre"}]}

    adapter = MagicMock()
    adapter.search_manga.side_effect = search
    repository = MagicMock()
    repository.get_manga.return_value = manga
    service = SourceDiscoveryService(
        suwayomi_adapter=adapter, manga_repository=repository
    )

    result = service.discover("one-piece", SOURCES[:1])

    assert appels == ["One Piece", "Wan Pisu"]
    assert len(result["bindings"]) == 1
    assert MangaSourceBinding.objects.get(manga=manga, source_id="111")


@pytest.mark.django_db
def test_une_correspondance_exacte_ARRETE_les_replis(manga):
    """Le plafond ne suffit pas : une source qui a l'oeuvre au premier essai ne
    doit pas payer trois requetes de plus."""
    appels = []

    def search(source_id, **kwargs):
        appels.append(kwargs.get("query"))
        return {"mangas": [{"id": "42", "title": "One Piece"}]}

    adapter = MagicMock()
    adapter.search_manga.side_effect = search
    repository = MagicMock()
    repository.get_manga.return_value = manga
    service = SourceDiscoveryService(
        suwayomi_adapter=adapter, manga_repository=repository
    )

    service.discover("one-piece", SOURCES[:1])

    assert appels == ["One Piece"]


@pytest.mark.django_db
def test_sans_aucun_exact_c_est_la_PREMIERE_reponse_qui_fait_suggestion(manga):
    """Faute d'exact il reste a proposer quelque chose : la premiere reponse
    non vide, celle du titre principal, et non la derniere essayee."""

    def search(source_id, **kwargs):
        if kwargs.get("query") == "One Piece":
            return {"mangas": [{"id": "99", "title": "Autre Oeuvre"}]}
        return {"mangas": [{"id": "88", "title": "Encore Autre Chose"}]}

    adapter = MagicMock()
    adapter.search_manga.side_effect = search
    repository = MagicMock()
    repository.get_manga.return_value = manga
    service = SourceDiscoveryService(
        suwayomi_adapter=adapter, manga_repository=repository
    )

    result = service.discover("one-piece", SOURCES[:1])

    assert result["bindings"] == []
    assert [s["matched_title"] for s in result["suggestions"]] == ["Autre Oeuvre"]


@pytest.mark.django_db
def test_les_replis_sont_plafonnes(manga):
    """Sans plafond, une fiche a vingt titres alternatifs multiplierait par
    vingt le cout d'une decouverte, sur une machine reveillee pour l'occasion."""
    manga.alternative_titles = [f"Titre {i}" for i in range(20)]
    manga.save()
    appels = []

    def search(source_id, **kwargs):
        appels.append(kwargs.get("query"))
        return {"mangas": []}

    adapter = MagicMock()
    adapter.search_manga.side_effect = search
    repository = MagicMock()
    repository.get_manga.return_value = manga
    service = SourceDiscoveryService(
        suwayomi_adapter=adapter, manga_repository=repository
    )

    service.discover("one-piece", SOURCES[:1])

    # 1 requete principale + 3 replis au maximum
    assert len(appels) <= 4
