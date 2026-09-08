"""L'index textuel : ecrit depuis la BASE, sous les cles que le lecteur interroge.

Mesure le 2026-09-07 en SQL brut sur la prod : les 14 collections textuelles
(anime_thematic, character_vibe, movie_plot...) n'ont JAMAIS existe -- seules
les deux collections visuelles (CCIP, CLIP) sont peuplees. Les scripts
`pipeline/*/vectorize_*.py` lisent des JSON bakes et ecrivent dans la base
locale (Neon) ; le job nocturne qui devait les rejouer en prod mourait avant.
La similarite et la recommandation textuelles interrogeaient du vide.

Le lecteur (`PGVectorRepositoryAdapter.get_nearest_neighbors`) resout le type
de media en collection, puis fait `coll.get(ids=[str(item_id)])` avec l'id que
lui passent les jeux -- l'`external_id` NU du catalogue (`undercover_service`
passe `civil_data["id"]`). L'ecrivain doit donc ecrire exactement ca : meme
table type -> collection (UNE definition, importee des deux cotes), id nu,
metadonnees portant `title`/`name` que les lecteurs affichent.
"""

from types import SimpleNamespace

import pytest
from adapters.persistence.pgvector_repository_adapter import (
    PGVectorRepositoryAdapter,
)
from core.domain.exceptions import InferenceError
from core.domain.services.text_index import (
    TEXT_COLLECTIONS,
    TextIndexService,
    metadata_for,
    text_for,
)


def _item(**overrides):
    base = dict(
        external_id="5114",
        media_type="Anime",
        title="Fullmetal Alchemist: Brotherhood",
        title_english="Fullmetal Alchemist: Brotherhood",
        description="Deux freres alchimistes cherchent la pierre philosophale.",
        synopsis_fr=None,
        synopsis_en=None,
        image_url="https://img.invalid/fma.jpg",
        release_year=2009,
    )
    base.update(overrides)
    return SimpleNamespace(**base)


class _Repo:
    """Enregistre ce qui est ecrit -- pas un MagicMock : `strict` doit etre
    RECU, pas seulement accepte, et une ecriture qui echoue doit lever."""

    def __init__(self):
        self.calls = []

    def upsert_items(self, collection_name, ids, embeddings, metadatas, **kw):
        self.calls.append((collection_name, ids, embeddings, metadatas, kw))


def _embed(texts):
    return [[float(len(t)), 1.0] for t in texts]


# --- une seule table type -> collection ------------------------------------


def test_the_writer_and_the_reader_share_one_collection_table():
    """Deux tables divergeraient a la premiere retouche, et plus rien ne se
    retrouverait -- exactement ce que `resolve_text_embedding_model_id` a du
    corriger pour le MODELE. La table est definie une fois, dans le domaine, et
    l'adaptateur lecteur l'importe."""
    reader = PGVectorRepositoryAdapter(project_root=".")

    assert dict(reader.coll_names) == dict(TEXT_COLLECTIONS)
    assert TEXT_COLLECTIONS["Character"] == "character_vibe"
    assert TEXT_COLLECTIONS["Anime"] == "anime_thematic"


def test_the_collection_table_is_frozen():
    with pytest.raises(TypeError):
        TEXT_COLLECTIONS["Anime"] = "autre"  # type: ignore[index]


# --- ce qu'on embarque, ce qu'on range a cote ---------------------------------


def test_text_prefers_description_then_synopses_and_skips_empty():
    assert text_for(_item()).startswith("Deux freres")
    assert text_for(_item(description="", synopsis_fr="Résumé FR")) == "Résumé FR"
    assert (
        text_for(_item(description=None, synopsis_fr="  ", synopsis_en="EN plot"))
        == "EN plot"
    )
    assert text_for(_item(description=None, synopsis_fr=None, synopsis_en=None)) is None


def test_metadata_carries_what_the_readers_display():
    """`undercover_service` lit `title` ou `name` ; les fiches lisent
    `external_id`/`media_type`. Une metadonnee sans `title` rend un voisin
    sans nom -- inutilisable, silencieusement."""
    meta = metadata_for(_item())

    assert meta["title"] == "Fullmetal Alchemist: Brotherhood"
    assert meta["name"] == "Fullmetal Alchemist: Brotherhood"
    assert meta["external_id"] == "5114"
    assert meta["media_type"] == "Anime"
    assert meta["image_url"] == "https://img.invalid/fma.jpg"
    assert meta["release_year"] == 2009


# --- l'ecriture -------------------------------------------------------------


def test_index_writes_bare_external_ids_into_the_type_collection():
    repo = _Repo()
    service = TextIndexService(repository=repo, embedding_fn=_embed)

    report = service.index(
        "Anime", [_item(), _item(external_id="1", title="Cowboy Bebop")]
    )

    assert report.written == 2 and report.skipped == 0
    ((collection, ids, embeddings, metadatas, kw),) = repo.calls
    assert collection == "anime_thematic"
    assert ids == ["5114", "1"], "l'id NU, celui que get_nearest_neighbors recoit"
    assert len(embeddings) == 2 and embeddings[0][1] == 1.0
    assert [m["title"] for m in metadatas] == [
        "Fullmetal Alchemist: Brotherhood",
        "Cowboy Bebop",
    ]
    assert kw.get("strict") is True, (
        "sans strict, un upsert echoue en silence et le rapport annonce des "
        "vecteurs qui n'existent pas -- le mensonge que build_visual_index refuse"
    )


def test_items_without_text_are_skipped_and_counted_not_written():
    repo = _Repo()
    service = TextIndexService(repository=repo, embedding_fn=_embed)

    report = service.index(
        "Manga",
        [_item(media_type="Manga"), _item(description=None, media_type="Manga")],
    )

    assert report.written == 1 and report.skipped == 1
    assert repo.calls[0][1] == ["5114"]


def test_an_unknown_media_type_is_refused_not_routed_at_random():
    service = TextIndexService(repository=_Repo(), embedding_fn=_embed)

    with pytest.raises(ValueError):
        service.index("Podcast", [_item(media_type="Podcast")])


def test_an_empty_vector_is_refused():
    """Un vecteur vide n'est pas un resultat : il classerait arbitrairement."""
    service = TextIndexService(repository=_Repo(), embedding_fn=lambda texts: [[]])

    with pytest.raises(InferenceError):
        service.index("Anime", [_item()])


def test_nothing_to_write_writes_nothing():
    repo = _Repo()
    service = TextIndexService(repository=repo, embedding_fn=_embed)

    report = service.index("Anime", [])

    assert (report.written, report.skipped) == (0, 0)
    assert repo.calls == []
