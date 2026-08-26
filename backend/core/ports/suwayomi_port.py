from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional


class SuwayomiPort(ABC):

    @abstractmethod
    def get_sources(self) -> List[Dict[str, Any]]:
        """Fetch all installed manga sources from Suwayomi."""
        pass

    @abstractmethod
    def get_source_filters(self, source_id: str) -> List[Dict[str, Any]]:
        """Fetch the filter tree for a manga source from Suwayomi."""
        pass

    @abstractmethod
    def search_manga(
        self,
        source_id: str,
        query: str = "",
        page: int = 1,
        filters: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        """Search / list popular manga from a source (paginé).

        Retourne ``{"mangas": [...], "hasNextPage": bool}``.
        """
        pass

    @abstractmethod
    def find_last_page(
        self,
        source_id: str,
        query: str = "",
        filters: Optional[List[Dict[str, Any]]] = None,
    ) -> int:
        """Trouve le numéro de la dernière page (recherche exponentielle puis binaire sur `hasNextPage`)."""
        pass

    @abstractmethod
    def find_page_for_letter(
        self,
        source_id: str,
        query: str,
        letter: str,
        last_page: int,
        filters: Optional[List[Dict[str, Any]]] = None,
    ) -> int:
        """Page où commence une lettre donnée, par recherche binaire sur l'initiale du 1er titre."""
        pass

    @abstractmethod
    def get_manga_details(self, suwayomi_manga_id: str) -> Dict[str, Any]:
        """Fetch details of a manga by its ID from Suwayomi."""
        pass

    @abstractmethod
    def fetch_manga_details(self, suwayomi_manga_id: str) -> Dict[str, Any]:
        """Fetch the FULL manga fiche from the source (description, author, genres…)."""
        pass

    @abstractmethod
    def get_chapters(self, suwayomi_manga_id: str) -> List[Dict[str, Any]]:
        """Fetch chapters for a given manga ID from Suwayomi."""
        pass

    @abstractmethod
    def get_pages(self, suwayomi_chapter_id: str) -> List[str]:
        """Fetch page image URLs/paths for a given chapter ID."""
        pass

    @abstractmethod
    def update_chapters_read_state(
        self,
        chapter_ids: List[str],
        is_read: bool,
        last_page_read: Optional[int] = None,
    ) -> bool:
        """Mirror reading state back to Suwayomi."""
        pass

    @abstractmethod
    def get_extensions(self) -> List[Dict[str, Any]]:
        """Fetch all extensions (installed and available) from Suwayomi."""
        pass

    def get_extension_icon(self, pkg: str) -> Optional[Dict[str, Any]]:
        """Les octets du logo d'une extension : `{content_type, data}` ou `None`.

        Volontairement NON abstraite. Un adaptateur incapable de rendre une
        icône reste un adaptateur valable — l'appelant doit de toute façon
        savoir se passer d'image. La rendre abstraite obligerait chaque double
        de test à l'implémenter pour un détail d'affichage.
        """
        return None

    @abstractmethod
    def update_extensions(self, ids: List[str], action: str) -> List[Dict[str, Any]]:
        """Perform an action (install, uninstall, update) on specific extensions in Suwayomi."""
        pass
