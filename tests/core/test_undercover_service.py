import random
from unittest.mock import MagicMock

import pytest
from core.domain.services.undercover_service import UndercoverService


@pytest.fixture
def mock_catalog_service():
    return MagicMock()


@pytest.fixture
def mock_similarity_service():
    return MagicMock()


@pytest.fixture
def undercover_service(mock_catalog_service, mock_similarity_service):
    return UndercoverService(
        catalog_service=mock_catalog_service, similarity_service=mock_similarity_service
    )


def test_start_game_success(
    undercover_service, mock_catalog_service, mock_similarity_service
):
    item1 = {"id": 1, "title": "Naruto", "image": "naruto.jpg"}
    item2 = {"id": 2, "title": "Sasuke", "image": "sasuke.jpg"}

    mock_catalog_service.get_catalog.return_value = {
        "lookup": [item1, item2],
        "title_to_full_data": {"Naruto": item1, "Sasuke": item2},
    }

    # Simuler Naruto -> Sasuke comme voisin proche
    mock_similarity_service.find_similar_items.return_value = {"metadatas": [[item2]]}

    res = undercover_service.start_game(
        "Anime", "Normal", ["P1", "P2"], {"Anime": {"Normal": 100}}
    )

    assert "civil_word" in res
    assert "undercover_word" in res
    assert len(res["assignments"]) == 2
    assert any(a["role"] == "Undercover" for a in res["assignments"].values())
    assert any(a["role"] == "Civil" for a in res["assignments"].values())


def test_the_impostor_word_is_a_semantic_neighbour_with_the_metadata_the_index_really_writes(
    undercover_service, mock_catalog_service, mock_similarity_service
):
    """Mesure du 2026-09-19 en prod, les collections textuelles enfin pleines :
    « Semantic word selection failed for Undercover: 'id' » a chaque tirage, et
    l'imposteur restait tire au hasard (GATE contre Komi-san). L'index ecrit
    ses metadonnees par `text_index.metadata_for` -- `external_id`, jamais
    `id` -- et le service excluait le mot civil par `m["id"]`. Le test d'avant
    fournissait des voisins avec `id`, une forme que l'ecrivain ne produit pas :
    il verifiait un contrat imaginaire. Celui-ci utilise la vraie fonction."""
    from types import SimpleNamespace

    from core.domain.services.text_index import metadata_for

    naruto = {"id": 20, "title": "NARUTO", "image": "n.jpg"}
    sd = {"id": 12345, "title": "NARUTO SD", "image": "sd.jpg"}
    komi = {"id": 999, "title": "Komi-san", "image": "k.jpg"}
    mock_catalog_service.get_catalog.return_value = {
        "lookup": [naruto],
        "title_to_full_data": {"NARUTO": naruto, "NARUTO SD": sd, "Komi-san": komi},
    }
    # Les voisins tels que pgvector les rend : le civil lui-meme en premier
    # (distance 0), puis un vrai voisin -- metadonnees de l'ECRIVAIN.
    rows = [
        metadata_for(
            SimpleNamespace(
                title="NARUTO",
                external_id="20",
                media_type="Anime",
                image_url=None,
                release_year=None,
            )
        ),
        metadata_for(
            SimpleNamespace(
                title="NARUTO SD",
                external_id="12345",
                media_type="Anime",
                image_url=None,
                release_year=None,
            )
        ),
    ]
    mock_similarity_service.find_similar_items.return_value = {"metadatas": [rows]}

    random.seed(1)
    civil, undercover = undercover_service._pick_single_pair(
        "Anime", "Normal", {"Anime": {"Normal": 100}}
    )

    assert civil["label"] == "NARUTO"
    assert undercover["label"] == "NARUTO SD", (
        "le mot de l'imposteur doit etre le voisin semantique, pas un tirage au "
        "hasard dans le catalogue"
    )


# ---------------------------------------------------------------------------
# La paire croisee : c'est la moitie du service, et elle n'etait couverte par
# RIEN (43 % au relevé du 2026-09-09, 108 instructions non couvertes -- le plus
# gros gisement du dépôt). Le seul test existant exerce la voie mono-categorie.
#
# Ce qui est asservi ici n'est pas du volume de lignes mais la REGLE PRODUIT que
# le code enonce deux fois en commentaire : « au moins un mot de la paire doit
# venir d'une categorie ancre (anime/manga/perso) ». La violer ne leve rien --
# les joueurs recoivent simplement « Tom Hanks » contre « Zelda » dans un jeu
# d'anime, et la partie est injouable sans qu'aucun journal ne le dise.

ANIMES = {"Naruto", "Bleach", "One Piece", "Death Note"}
ACTEURS = {"Tom Hanks", "Meryl Streep", "Toshiro Mifune"}


def _catalogue(categorie):
    """Rend un catalogue au format attendu par `_load_pool` (lookup + index)."""
    if categorie == "Anime":
        items = [
            {
                "title": t,
                "genres": ["Action", "Adventure"],
                "description": "shonen ninja pirate aventure",
            }
            for t in sorted(ANIMES)
        ]
    elif categorie == "Actor":
        items = [
            {"name": n, "biography": "acteur cinema hollywood carriere"}
            for n in sorted(ACTEURS)
        ]
    else:
        return {}
    cle = "title" if categorie == "Anime" else "name"
    return {"lookup": items, "title_to_full_data": {i[cle]: i for i in items}}


def test_un_civil_hors_ancre_force_l_infiltre_sur_une_ancre(
    undercover_service, mock_catalog_service
):
    """L'invariant, sur les deux branches du tirage.

    Graine fixee : le test doit etre reproductible ET prouver qu'il a bien
    traverse le cas qui compte (civil hors ancre), sinon il pourrait etre vert
    en n'ayant tire que des civils anime.
    """
    mock_catalog_service.get_catalog.side_effect = _catalogue
    random.seed(20260909)

    civils_hors_ancre = 0
    for _ in range(40):
        res = undercover_service.start_game(
            ["Anime", "Actor"], "Normal", ["P1", "P2"], {}
        )
        assert res, "aucune paire rendue alors qu'une ancre est cochee"
        civil, infiltre = res["civil_word"], res["undercover_word"]

        assert civil in ANIMES or infiltre in ANIMES, (
            f"paire entierement hors ancre : {civil!r} contre {infiltre!r} -- "
            "les joueurs recoivent deux mots sans rapport avec l'univers du jeu"
        )
        if civil in ACTEURS:
            civils_hors_ancre += 1

    assert civils_hors_ancre, (
        "le cas qui compte -- civil hors ancre -- n'a jamais ete tire : "
        "le test serait vert sans rien mesurer"
    )


def test_sans_aucune_ancre_cochee_aucune_partie_ne_demarre(
    undercover_service, mock_catalog_service
):
    """Ce test pin le RESULTAT observable, et la mutation dit pourquoi.

    La regle est defendue par TROIS couches independantes, mesure faite le
    2026-09-09 : `start_game` refuse quand `anchors` est vide,
    `_pick_cross_pair` refuse a nouveau quand `anchor_cats` l'est, et -- meme
    les deux retirees -- la construction des candidats se restreint aux ancres,
    donc la liste ressort vide et la fonction rend `None` malgre tout.

    Consequence a ne pas se cacher : ce test ne mord AUCUNE des trois prise
    isolement. Les trois retirees ensemble, il tombe. C'est donc un filet contre
    l'effondrement complet de la regle, pas une garde de direction sur un
    gardien precis -- celle-la, c'est
    `test_un_civil_hors_ancre_force_l_infiltre_sur_une_ancre`, qui rougit sur la
    seule mutation de `other_cats = anchor_cats`.
    """
    mock_catalog_service.get_catalog.side_effect = _catalogue

    res = undercover_service.start_game(["Actor"], "Normal", ["P1", "P2"], {})

    assert res == {}, (
        "une partie a demarre sans aucune categorie ancre : la regle produit dit "
        "qu'un mot de la paire doit toujours en etre une"
    )


def test_les_deux_mots_de_la_paire_sont_toujours_differents(
    undercover_service, mock_catalog_service
):
    """Civil et infiltre partageant le meme mot rendent la partie ininstruisible :
    personne ne peut etre demasque."""
    mock_catalog_service.get_catalog.side_effect = _catalogue
    random.seed(1)

    for _ in range(30):
        res = undercover_service.start_game(
            ["Anime", "Actor"], "Normal", ["P1", "P2"], {}
        )
        assert res["civil_word"] != res["undercover_word"]


def test_une_categorie_dont_le_pool_est_injoignable_ne_casse_pas_la_partie(
    undercover_service, mock_catalog_service
):
    """`_load_pool` est enveloppe d'un `except` qui journalise : la partie doit
    continuer sur les categories restantes, pas rendre {}."""

    def _catalogue_ou_panne(categorie):
        if categorie == "Actor":
            raise RuntimeError("catalogue indisponible")
        return _catalogue(categorie)

    mock_catalog_service.get_catalog.side_effect = _catalogue_ou_panne
    random.seed(2)

    res = undercover_service.start_game(["Anime", "Actor"], "Normal", ["P1", "P2"], {})

    assert res, "la panne d'une categorie a emporte toute la partie"
    assert res["civil_word"] in ANIMES and res["undercover_word"] in ANIMES


# --- Le pool VGChar vient d'un artefact, pas du catalogue ---------------------


def test_vg_chars_are_read_from_the_lookup_artifact_under_project_root(
    tmp_path, mock_catalog_service, mock_similarity_service
):
    """`_load_vg_chars` n'avait pas de test : la racine vient de
    `repository.project_root` (ou de `sql_repository` à défaut) et le fichier
    est `data/artifacts/vg_char_data_for_lookup.json`. Un changement de nom ou
    de racine tuerait la catégorie VGChar en silence."""
    artifacts = tmp_path / "data" / "artifacts"
    artifacts.mkdir(parents=True)
    (artifacts / "vg_char_data_for_lookup.json").write_text(
        '[{"name": "Cloud Strife", "image": "cloud.png"}, {"name": "Tifa", "image": "tifa.png"}]',
        encoding="utf-8",
    )
    mock_catalog_service.repository.project_root = str(tmp_path)
    service = UndercoverService(mock_catalog_service, mock_similarity_service)

    chars = service._load_vg_chars()

    assert [c["name"] for c in chars] == ["Cloud Strife", "Tifa"]


def test_vg_chars_fall_back_to_the_sql_repository_root(
    tmp_path, mock_catalog_service, mock_similarity_service
):
    artifacts = tmp_path / "data" / "artifacts"
    artifacts.mkdir(parents=True)
    (artifacts / "vg_char_data_for_lookup.json").write_text("[]", encoding="utf-8")
    mock_catalog_service.repository.project_root = ""
    mock_catalog_service.sql_repository.project_root = str(tmp_path)
    service = UndercoverService(mock_catalog_service, mock_similarity_service)

    assert service._load_vg_chars() == []
