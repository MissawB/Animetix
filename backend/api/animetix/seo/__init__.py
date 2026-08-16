"""Métadonnées de page injectées par le serveur et rejouées par le client."""

from .metadata import DEFAULT_LANGUAGE, LANGUAGES, PageMetadata, absolute_url
from .render import render_head

__all__ = [
    "LANGUAGES",
    "DEFAULT_LANGUAGE",
    "PageMetadata",
    "absolute_url",
    "render_head",
]
