import logging

from django.http import HttpResponse
from django.template import loader
from django.utils.translation import get_language

from ..seo import inject, resolve

logger = logging.getLogger(__name__)


def spa_view(request, path=None):
    """Sert l'application React, `<head>` renseigné pour les robots.

    Les robots de partage (Discord, Twitter, Facebook…) n'exécutent aucun
    JavaScript : sans cette injection ils ne voient qu'une coquille vide. Le
    client retire ensuite les nœuds `data-seo="server"` et pose les siens.
    """
    document = loader.render_to_string("index.html", request=request)
    language = get_language() or "fr"
    try:
        document = inject(document, resolve(request.path, language), language)
    except Exception:  # pragma: no cover - filet
        logger.exception("Résolution SEO impossible pour %s", request.path)
    return HttpResponse(document)
