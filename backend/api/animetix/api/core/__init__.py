"""Core API views, split by domain.

Star re-exports preserve the public surface of the former monolithic
``core.py`` (``api_views`` star-imports this package, and URLs resolve the
view classes through it). Tests patch the domain submodules directly.
"""

from .accounts import *  # noqa: F401, F403
from .config import *  # noqa: F401, F403
from .library_backup import *  # noqa: F401, F403
from .library_migration import *  # noqa: F401, F403
from .manga import *  # noqa: F401, F403
from .manga.source_bindings import (  # noqa: F401
    MangaSourceBindingActivateView,
    MangaSourceBindingDiscoverView,
    MangaSourceBindingListView,
)
from .media import *  # noqa: F401, F403
from .suwayomi import *  # noqa: F401, F403
from .suwayomi_downloads import *  # noqa: F401, F403
from .suwayomi_status import SuwayomiStatusView  # noqa: F401
