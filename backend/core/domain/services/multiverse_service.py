"""Ce que le lab Multiverse a conservé : les univers synthétiques, en base.

Jusqu'au 2026-09-12 ce service interrogeait Neo4j (`MATCH (m:Media
{is_synthetic: true})…`) ; aucune instance n'existe en production, donc la
galerie et le catalogue servaient toujours vide. Il lit maintenant
`SyntheticUniverse` (Postgres) et rend les enregistrements dans la forme que
`MultiversePresenter` attendait déjà — le présentateur et la page catalogue
n'ont pas bougé.
"""

from typing import Any, Dict, List, Optional, Tuple


def universe_record(u) -> Dict[str, Any]:
    """Un univers comme « media » : la forme lue par le présentateur et le PDF."""
    return {
        "id": u.id,
        "name": u.name,
        "description": u.description,
        "cosmology": u.cosmology,
        "factions": u.factions or [],
        "episodes": u.episodes or [],
        "created_at": u.created_at.isoformat() if u.created_at else None,
        "creator_name": u.creator.username if u.creator_id and u.creator else None,
    }


def serialize_universe(u) -> Dict[str, Any]:
    """La réponse de synthèse : l'univers entier, tel qu'il est conservé."""
    return {
        **universe_record(u),
        "genre": u.genre,
        "characters": u.characters or [],
        "is_public": u.is_public,
    }


class MultiverseService:
    # `neo4j_manager` est accepté pour ne pas casser un câblage qui le
    # passerait encore ; il n'est plus lu.
    def __init__(self, neo4j_manager: Optional[Any] = None):
        self.neo4j_manager = neo4j_manager

    @staticmethod
    def _public():
        from animetix.models import SyntheticUniverse  # noqa: E402

        return SyntheticUniverse.objects.filter(is_public=True).select_related(
            "creator"
        )

    def get_gallery_raw_data(self) -> List[Dict[str, Any]]:
        """Un enregistrement par univers : `m` (l'univers), `g` (son genre),
        `characters` (ses personnages)."""
        return [
            {
                "m": universe_record(u),
                "g": {"name": u.genre},
                "characters": list(u.characters or []),
            }
            for u in self._public()
        ]

    def get_catalog_raw_data(
        self,
        search: str = "",
        genre_filter: str = "",
        sort_by: str = "newest",
        page: int = 1,
        page_size: int = 12,
    ) -> Tuple[List[Dict[str, Any]], int, List[Dict[str, Any]]]:
        """Catalogue filtrable, paginé, trié. Rend (enregistrements, total, genres)."""
        from django.db.models import Q

        qs = self._public()
        if search:
            qs = qs.filter(
                Q(name__icontains=search)
                | Q(description__icontains=search)
                | Q(cosmology__icontains=search)
            )
        if genre_filter:
            qs = qs.filter(genre__iexact=genre_filter)

        total = qs.count()
        # `-id` départage deux univers créés dans le même tic d'horloge : sans
        # lui, « newest » et la pagination rendaient un ordre arbitraire.
        universes = list(qs.order_by("-created_at", "-id"))
        if sort_by == "name":
            universes.sort(key=lambda u: u.name.lower())
        elif sort_by == "characters":
            universes.sort(key=lambda u: len(u.characters or []), reverse=True)
        # « newest » : l'ordre par défaut du modèle (created_at décroissant).

        skip = (page - 1) * page_size
        page_items = universes[skip : skip + page_size]
        results = [
            {
                "media": universe_record(u),
                "genre": {"name": u.genre},
                "characters": list(u.characters or []),
                "char_count": len(u.characters or []),
            }
            for u in page_items
        ]

        genre_counts: Dict[str, int] = {}
        for genre in self._public().values_list("genre", flat=True):
            genre_counts[genre] = genre_counts.get(genre, 0) + 1
        genre_results = [
            {"name": name, "count": count}
            for name, count in sorted(genre_counts.items(), key=lambda kv: -kv[1])
        ]
        return results, total, genre_results

    def get_universe_pdf_raw_data(self, universe_name: str) -> Optional[Dict[str, Any]]:
        """L'univers nommé, pour la fiche PDF ; None s'il n'existe pas."""
        u = self._public().filter(name=universe_name).first()
        if u is None:
            return None
        # Les « relations » venaient des arêtes Neo4j ; les factions jouent ce
        # rôle dans la fiche : ce sont les entités liées à l'univers.
        relations = [
            {
                "rel_type": "FACTION",
                "labels": ["Faction"],
                "properties": {
                    "name": f.get("name", ""),
                    "description": f.get("description", ""),
                },
                "is_outgoing": True,
            }
            for f in (u.factions or [])
            if isinstance(f, dict) and f.get("name")
        ]
        return {
            "media": universe_record(u),
            "genre": {"name": u.genre},
            "characters": list(u.characters or []),
            "relations": relations,
        }
