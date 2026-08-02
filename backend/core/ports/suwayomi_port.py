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
        self, source_id: str, query: str = "", page: int = 1
    ) -> Dict[str, Any]:
        """Search / list popular manga from a source (paginé).

        Retourne ``{"mangas": [...], "hasNextPage": bool}``.
        """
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

    @abstractmethod
    def update_extensions(self, ids: List[str], action: str) -> List[Dict[str, Any]]:
        """Perform an action (install, uninstall, update) on specific extensions in Suwayomi."""
        pass
