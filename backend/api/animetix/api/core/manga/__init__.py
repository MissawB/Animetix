"""Vues manga, decoupees par responsabilite.

Les re-exports etoile preservent la surface publique de l'ancien module
``manga.py`` : ``core/__init__.py`` l'importe en etoile, et les URLs resolvent
les classes de vue a travers lui. Meme motif que le decoupage de ``core.py``.

**Les tests patchent les sous-modules, pas ce paquet** : un
``patch("...core.manga.X")`` ne mordrait plus, puisque chaque vue resout ses
noms dans SON module.
"""

from .categories import *  # noqa: F401, F403
from .chapters import *  # noqa: F401, F403
from .favorites import *  # noqa: F401, F403
from .helpers import *  # noqa: F401, F403
from .progress import *  # noqa: F401, F403
from .source_bindings import *  # noqa: F401, F403
from .trackers import *  # noqa: F401, F403
