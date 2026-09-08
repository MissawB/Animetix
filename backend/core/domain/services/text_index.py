"""Index textuel du catalogue : une collection par type de media, depuis la BASE.

Mesure le 2026-09-07 en SQL brut sur la prod : les 14 collections textuelles
(anime_thematic, character_vibe, movie_plot...) n'avaient JAMAIS existe --
seules les deux collections visuelles (CCIP, CLIP) etaient peuplees. Les
scripts `pipeline/*/vectorize_*.py` lisent des JSON bakes et ecrivent dans la
base LOCALE ; le job nocturne cense les rejouer en prod mourait avant. La
similarite et la recommandation textuelles interrogeaient du vide.

Comme `visual_index`, la source est la base (`MediaItem`), pas les JSON : c'est
elle qui sert le catalogue, donc elle seule porte les identifiants que
quelqu'un interrogera. Le lecteur (`PGVectorRepositoryAdapter
.get_nearest_neighbors`) fait `coll.get(ids=[str(item_id)])` avec l'external_id
NU que lui passent les jeux ; on ecrit donc l'external_id nu. Pas de cle
composite ici, contrairement a la cible `work` du visuel : chaque type a SA
collection, un id d'anime ne peut pas ecraser un id de film.

`TEXT_COLLECTIONS` est LA table type -> collection. Le lecteur l'importe ; une
seconde copie divergerait a la premiere retouche et plus rien ne se
retrouverait -- ce que `resolve_text_embedding_model_id` a deja du corriger
pour le modele.
"""

import logging
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence

from ..exceptions import InferenceError

logger = logging.getLogger("animetix.text_index")

TEXT_COLLECTIONS: Mapping[str, str] = MappingProxyType(
    {
        "Anime": "anime_thematic",
        "Manga": "manga_thematic",
        "Character": "character_vibe",
        "Movie": "movie_thematic",
        "Game": "game_thematic",
        "Actor": "actor_vibe",
    }
)


def text_for(item: Any) -> Optional[str]:
    """Le texte embarque : la description, sinon un synopsis. None = rien a
    indexer (une fiche sans texte n'a pas de place dans un espace semantique)."""
    for field in ("description", "synopsis_fr", "synopsis_en"):
        value = getattr(item, field, None)
        if value and str(value).strip():
            return str(value).strip()
    return None


def metadata_for(item: Any) -> Dict[str, Any]:
    """Ce que les lecteurs affichent ou resolvent : `undercover_service` lit
    `title` ou `name`, les fiches lisent `external_id`/`media_type`. Compact,
    volontairement -- la fiche complete est dans la base, pas dans le vecteur."""
    title = getattr(item, "title", None) or getattr(item, "name", None) or ""
    return {
        "title": title,
        "name": title,
        "external_id": str(getattr(item, "external_id", "")),
        "media_type": getattr(item, "media_type", None),
        "image_url": getattr(item, "image_url", None),
        "release_year": getattr(item, "release_year", None),
    }


@dataclass(frozen=True)
class IndexReport:
    written: int
    skipped: int


class TextIndexService:
    """Ecrit des vecteurs de texte. `embedding_fn` DOIT etre celle du lecteur
    (meme classe, meme `resolve_text_embedding_model_id()`), sinon les
    distances entre deux espaces ne veulent rien dire."""

    def __init__(
        self, repository: Any, embedding_fn: Callable[[List[str]], List[List[float]]]
    ):
        self.repository = repository  # ecriture : upsert_items
        self.embedding_fn = embedding_fn

    @staticmethod
    def collection(media_type: str) -> str:
        if media_type not in TEXT_COLLECTIONS:
            raise ValueError(
                f"Type de media sans collection textuelle : {media_type!r}"
            )
        return TEXT_COLLECTIONS[media_type]

    def index(self, media_type: str, items: Sequence[Any]) -> IndexReport:
        """Un lot : embarque, puis ecrit en mode strict -- un upsert qui echoue
        LEVE, il ne se deguise pas en succes (le rapport ne compte que ce qui
        est reellement dans la collection)."""
        collection = self.collection(media_type)
        ids: List[str] = []
        texts: List[str] = []
        metadatas: List[Dict[str, Any]] = []
        skipped = 0
        for item in items:
            text = text_for(item)
            if text is None:
                skipped += 1
                continue
            ids.append(str(item.external_id))
            texts.append(text)
            metadatas.append(metadata_for(item))

        if not ids:
            return IndexReport(written=0, skipped=skipped)

        embeddings = [list(v) for v in self.embedding_fn(texts)]
        # strict : un encodeur qui rend moins de vecteurs que de textes
        # decalerait chaque vecteur sur l'id du voisin, sans un mot.
        for vector, item_id in zip(embeddings, ids, strict=True):
            if not vector:
                raise InferenceError(
                    f"l'encodeur de texte a rendu un vecteur vide pour {item_id} -- "
                    "refus de l'indexer : il classerait arbitrairement."
                )

        self.repository.upsert_items(
            collection, ids, embeddings, metadatas, documents=texts, strict=True
        )
        return IndexReport(written=len(ids), skipped=skipped)
