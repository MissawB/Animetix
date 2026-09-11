"""La synchronisation du graphe cherchait ses fichiers au mauvais endroit.

Diagnostic du 2026-09-08. Le graphe Neo4j est vide depuis toujours, et trois
fautes independantes s'empilaient :

1. `run_sync_type_to_graph` est l'**etape 8**, la derniere du workflow
   d'ingestion -- workflow qui n'a jamais depasse le raffinement des
   personnages avant son delai d'une heure. L'etape n'etait donc jamais
   atteinte.
2. `BASE_DIR = dirname(dirname(__file__))` vaut `<repo>/backend`, donc le
   module cherchait `backend/data/processed/clean_root_animes.json`. Ce
   repertoire existe et il est **vide** : les catalogues vivent a la racine,
   dans `data/processed/` (5,5 Mo pour les animes seuls).
3. Un fichier absent ne produisait qu'un `logger.warning` suivi de
   `return 0` -- valeur que l'appelant ignore avant de journaliser
   « Neo4j Sync Complete ». **Un vert pour zero travail.**

C'est la faute 2 que ces tests ferment, et la faute 3 qu'ils rendent bruyante.
La faute 1 se corrige ailleurs (sortir la synchronisation de ce workflow), et
la base elle-meme n'existe plus cote Aura -- cf. TODO.
"""

import pathlib

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]


def _module():
    from pipeline import neo4j_sync

    return neo4j_sync


def test_every_configured_source_file_actually_exists():
    """Le coeur du bug : les chemins pointaient un niveau trop bas.

    Ce test lit les constantes du module et verifie chaque fichier sur le
    disque. Il aurait echoue depuis le premier jour.
    """
    # Depuis le 2026-09-11 le catalogue n'est plus versionne : il vit dans GCS
    # et s'hydrate par scripts/deploy/gcp/hydrate_assets_from_gcs.sh. Sur un
    # clone frais, `data/processed` est vide, et ce test ne saurait pas
    # distinguer « mauvais chemin » de « pas hydrate » : il s'ignore, comme
    # les autres tests qui lisent le catalogue reel. Il garde toute sa valeur
    # sur un poste hydrate et au build, ou les fichiers sont presents.
    if not list((ROOT / "data" / "processed").glob("*.json")):
        pytest.skip(
            "Catalogue non hydrate : lancer scripts/deploy/gcp/hydrate_assets_from_gcs.sh"
        )

    mod = _module()
    manquants = [
        (nom, chemin)
        for nom, chemin in (
            ("ANIME_DB", mod.ANIME_DB),
            ("MANGA_DB", mod.MANGA_DB),
            ("GAME_DB", mod.GAME_DB),
        )
        if not pathlib.Path(chemin).exists()
    ]

    assert not manquants, (
        "ces catalogues sont introuvables la ou le module les cherche : "
        f"{manquants} — le catalogue hydrate est dans {ROOT / 'data' / 'processed'}"
    )


def test_the_sources_resolve_under_the_repository_data_directory():
    """Garde de direction : sans lui, on pourrait « corriger » en creant des
    fichiers vides sous `backend/data/processed/`, ce qui satisferait le test
    ci-dessus tout en synchronisant zero noeud."""
    mod = _module()
    attendu = (ROOT / "data" / "processed").resolve()

    for nom, chemin in (
        ("ANIME_DB", mod.ANIME_DB),
        ("MANGA_DB", mod.MANGA_DB),
        ("GAME_DB", mod.GAME_DB),
    ):
        assert pathlib.Path(chemin).resolve().parent == attendu, (
            f"{nom} doit vivre sous {attendu}, pas sous "
            f"{pathlib.Path(chemin).resolve().parent}"
        )


def test_a_missing_source_is_loud_instead_of_returning_zero():
    """Un fichier absent rendait 0 en silence, et l'appelant journalisait
    « Neo4j Sync Complete ». Le workflow annoncait donc un succes pour un
    travail nul -- exactement le mode d'echec que ce depot paie en boucle."""
    mod = _module()

    with pytest.raises(FileNotFoundError):
        mod.run_sync_type_to_graph("TypeQuiNExistePas")
