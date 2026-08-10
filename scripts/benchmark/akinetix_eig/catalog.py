"""Substrat du banc : le catalogue que le endpoint sert vraiment.

Le chemin de production est SQL -- ``CatalogService.get_catalog`` appelle
``sql_repository.get_catalog_by_type(media_type, limit=2000)`` et ne retombe
sur le JSON de ``data/processed/`` que si la requete ne rend rien. Le banc suit
le meme ordre, et JOURNALISE lequel il a pris : les deux substrats ne sont pas
interchangeables (``micro_tags`` est vide cote SQL, plein cote JSON), donc un
resultat qui ne dit pas d'ou vient son catalogue ne veut rien dire.

Spec : docs/specs/2026-08-09-akinetix-eig-prod-benchmark-design.md
"""

import json
import os
import sys
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence

# Copie locale des bornes servies. Volontairement DUPLIQUEE plutot qu'importee :
# importer `animetix.services` exigerait Django au moment de l'import, et le
# test `test_difficulty_slice_matches_the_served_ranks` compare les deux tables,
# donc une divergence casse la suite au lieu de passer inapercue.
DIFFICULTY_RANK = {
    "Easy": 150,
    "Normal": 500,
    "Hard": 1200,
    "Impossible": 2000,
}

# Miroir de PgVectorRepositoryAdapter.db_files, pour le repli hors base.
JSON_CATALOGS = {
    "Anime": "data/processed/clean_root_animes.json",
    "Manga": "data/processed/clean_root_mangas.json",
    "Movie": "data/processed/clean_root_movies.json",
    "Game": "data/processed/clean_root_games.json",
}

FINE_ATTRIBUTES_PATH = "data/processed/akinetix_attributes.json"

# Plafond applique par CatalogService avant toute tranche de difficulte.
CATALOG_LIMIT = 2000


@dataclass
class Substrate:
    """Catalogue tranche, avec la provenance qui doit accompagner les chiffres."""

    items: List[Dict]
    fine_attributes: Dict
    source: str  # "sql" | "json"
    media_type: str
    difficulty: str

    @property
    def label(self) -> str:
        return (
            f"{self.media_type}/{self.difficulty} ({self.source}, n={len(self.items)})"
        )


def project_root() -> str:
    return os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))


def slice_by_difficulty(db: Sequence[Dict], difficulty: str) -> List[Dict]:
    """Tranche haute du catalogue, comme AkinetixGameStartView.

    Le catalogue est trie par popularite decroissante : la tranche est donc
    "les N plus connues", ce que le joueur choisit en reglant la difficulte.
    """
    if difficulty not in DIFFICULTY_RANK:
        raise ValueError(
            f"difficulte inconnue : {difficulty!r} (attendu {sorted(DIFFICULTY_RANK)})"
        )
    return list(db[: DIFFICULTY_RANK[difficulty]])


def load_fine_attributes(root: Optional[str] = None) -> Dict:
    """Attributs fins, par le meme fichier que CatalogService."""
    path = os.path.join(root or project_root(), FINE_ATTRIBUTES_PATH)
    if not os.path.exists(path):
        return {}
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def _load_from_sql(media_type: str) -> Optional[List[Dict]]:
    """Chemin de production. Rend None si Django ou la base est indisponible.

    Le repli est BRUYANT a dessein. Le 2026-08-09, trois bancs lances en
    parallele ont sature la base : deux lignes sont silencieusement passees sur
    le JSON, dont les attributs different (``micro_tags`` y est plein), et le
    resultat n'etait comparable a rien. Seul le champ `source` du JSON de sortie
    l'a revele apres coup -- une ligne sur stderr le dit maintenant tout de
    suite.
    """
    try:
        import django

        os.environ.setdefault("DJANGO_SETTINGS_MODULE", "animetix_project.settings")
        django.setup()
        from animetix.containers import get_container

        repository = get_container().core.catalog_service().sql_repository
        rows = repository.get_catalog_by_type(media_type, limit=CATALOG_LIMIT)
        if rows:
            return list(rows)
        print(
            f"[substrat] SQL n'a rien rendu pour {media_type} : repli sur le JSON, "
            "dont les attributs DIFFERENT (micro_tags). Resultat non comparable.",
            file=sys.stderr,
        )
        return None
    except Exception as exc:  # pragma: no cover - depend de l'environnement
        print(
            f"[substrat] SQL indisponible pour {media_type} ({type(exc).__name__}: "
            f"{str(exc)[:120]}) : repli sur le JSON, dont les attributs DIFFERENT. "
            "Resultat non comparable.",
            file=sys.stderr,
        )
        return None


def _load_from_json(media_type: str, root: str) -> List[Dict]:
    if media_type not in JSON_CATALOGS:
        raise ValueError(f"pas de catalogue JSON pour {media_type!r}")
    path = os.path.join(root, JSON_CATALOGS[media_type])
    with open(path, "r", encoding="utf-8") as handle:
        payload = json.load(handle)
    db = payload["db"] if isinstance(payload, dict) else payload
    return list(db[:CATALOG_LIMIT])


def load_substrate(
    media_type: str = "Anime",
    difficulty: str = "Normal",
    prefer: str = "sql",
    root: Optional[str] = None,
) -> Substrate:
    """Charge le catalogue par le chemin de prod, avec repli JSON declare."""
    root = root or project_root()
    db, source = None, "json"
    if prefer == "sql":
        db = _load_from_sql(media_type)
        source = "sql" if db else "json"
    if db is None:
        db = _load_from_json(media_type, root)
    return Substrate(
        items=slice_by_difficulty(db, difficulty),
        fine_attributes=load_fine_attributes(root),
        source=source,
        media_type=media_type,
        difficulty=difficulty,
    )
