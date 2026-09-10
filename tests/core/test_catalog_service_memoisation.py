"""Le catalogue memorisait ses ECHECS de lecture, pour la vie du processus.

`get_emoji_sequences` et `get_anime_episodes` lisent un fichier JSON produit par
un pipeline, puis memorisent le resultat :

    if self._emoji_sequences is not None:
        return self._emoji_sequences
    ...
    data = {}
    if os.path.exists(path):
        try:
            data = json.load(...)
        except Exception:
            logger.error(...)
    self._emoji_sequences = data
    return data

Le garde teste `is not None`, et `{}` n'est pas `None`. Un fichier ABSENT ou
ILLISIBLE au premier appel fige donc le vide, et aucun appel suivant ne
retentera -- meme quand le fichier existe.

Ce n'est pas theorique sur ce deploiement. Les artefacts arrivent par un volume
GCS-FUSE monte au demarrage du conteneur, et les fichiers eux-memes sont ecrits
par des pipelines qui tournent a part. Une instance Cloud Run qui lit trop tot
sert donc un jeu d'emojis vide jusqu'a son recyclage -- sans erreur, sans
symptome, avec un seul `logger.error` perdu au demarrage.

La memoisation elle-meme est LEGITIME et doit rester : le docstring
d'`get_anime_episodes` explique qu'il s'agit de plusieurs milliers de synopsis,
gardes hors de `MediaItem.metadata` precisement pour ne pas voyager a chaque
chargement de catalogue. On ne memorise donc que les SUCCES.
"""

import json

import pytest
from core.domain.services.catalog_service import CatalogService


class _Depot:
    """Un `RepositoryPort` reduit a ce que ces deux methodes consultent.

    Elles ne lisent que `project_root` -- le reste du port n'intervient pas, et
    un `MagicMock` ferait passer `project_root` pour un objet mock au lieu d'un
    chemin.
    """

    def __init__(self, racine):
        self.project_root = str(racine)


@pytest.fixture
def service(tmp_path):
    depot = _Depot(tmp_path)
    return CatalogService(repository=depot, sql_repository=depot), tmp_path


def _ecrire(racine, sous_dossier, nom, contenu):
    dossier = racine / sous_dossier
    dossier.mkdir(parents=True, exist_ok=True)
    chemin = dossier / nom
    chemin.write_text(contenu, encoding="utf-8")
    return chemin


# --- emoji ----------------------------------------------------------------


def test_un_fichier_emoji_absent_puis_present_est_bien_relu(service):
    """Le cas de production : le pipeline ecrit apres le demarrage."""
    svc, racine = service

    assert svc.get_emoji_sequences() == {}

    _ecrire(
        racine,
        "data/artifacts",
        "emoji_sequences.json",
        json.dumps({"Anime": {"1": ["🍥"]}}),
    )

    assert svc.get_emoji_sequences() == {"Anime": {"1": ["🍥"]}}, (
        "l'absence a ete memorisee : le jeu reste vide jusqu'au recyclage de "
        "l'instance"
    )


def test_un_fichier_emoji_illisible_n_empoisonne_pas_le_cache(service):
    """Un JSON tronque -- ecriture concurrente, volume monte a moitie -- ne doit
    pas figer le vide non plus."""
    svc, racine = service
    _ecrire(racine, "data/artifacts", "emoji_sequences.json", '{"Anime": {')

    assert svc.get_emoji_sequences() == {}

    _ecrire(
        racine,
        "data/artifacts",
        "emoji_sequences.json",
        json.dumps({"Anime": {"1": ["🍜"]}}),
    )

    assert svc.get_emoji_sequences() == {"Anime": {"1": ["🍜"]}}


def test_un_succes_emoji_est_bien_memorise(service, monkeypatch):
    """GARDE DE DIRECTION, et elle est indispensable.

    Le correctif ne doit pas devenir « relire a chaque appel » : ce fichier
    porte les sequences de tout le catalogue, et le docstring voisin rappelle
    qu'on parle de plusieurs milliers d'entrees gardees hors de
    `MediaItem.metadata` pour ne pas voyager a chaque chargement.

    On compte les OUVERTURES, pas les valeurs rendues : c'est la relecture qui
    coute.
    """
    svc, racine = service
    _ecrire(racine, "data/artifacts", "emoji_sequences.json", json.dumps({"Anime": {}}))

    ouvertures = []
    vrai_open = open

    def _open_compte(*args, **kwargs):
        ouvertures.append(args[0])
        return vrai_open(*args, **kwargs)

    monkeypatch.setattr("builtins.open", _open_compte)

    svc.get_emoji_sequences()
    svc.get_emoji_sequences()
    svc.get_emoji_sequences()

    assert len(ouvertures) == 1, (
        f"le fichier a ete relu {len(ouvertures)} fois : la memoisation des "
        "succes a disparu avec celle des echecs"
    )


# --- episodes -------------------------------------------------------------


def test_un_fichier_episodes_absent_puis_present_est_bien_relu(service):
    svc, racine = service

    assert svc.get_anime_episodes() == {}

    _ecrire(
        racine,
        "data/processed",
        "anime_episodes.json",
        json.dumps({"20": {"1": "Naruto"}}),
    )

    assert svc.get_anime_episodes() == {"20": {"1": "Naruto"}}


def test_un_succes_episodes_est_bien_memorise(service, monkeypatch):
    """Meme garde de direction : plusieurs milliers de synopsis."""
    svc, racine = service
    _ecrire(racine, "data/processed", "anime_episodes.json", json.dumps({"20": {}}))

    ouvertures = []
    vrai_open = open

    def _open_compte(*args, **kwargs):
        ouvertures.append(args[0])
        return vrai_open(*args, **kwargs)

    monkeypatch.setattr("builtins.open", _open_compte)

    svc.get_anime_episodes()
    svc.get_anime_episodes()

    assert len(ouvertures) == 1
