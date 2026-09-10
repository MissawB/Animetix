"""Vues sociales, decoupees par responsabilite.

Re-exports etoile : ``api_views`` importe ce paquet en etoile et les URLs
resolvent les vues a travers lui. Meme motif que ``core/`` et ``core/manga/``.
"""

from .clubs import *  # noqa: F401, F403
from .creative import *  # noqa: F401, F403
from .engagement import *  # noqa: F401, F403
from .helpers import *  # noqa: F401, F403
from .profiles import *  # noqa: F401, F403
from .support import *  # noqa: F401, F403
from .users import *  # noqa: F401, F403
