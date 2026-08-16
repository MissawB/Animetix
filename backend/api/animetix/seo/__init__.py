"""Métadonnées de page injectées par le serveur et rejouées par le client."""

from .metadata import (
    DEFAULT_LANGUAGE,
    DEFAULT_OG_IMAGE,
    LANGUAGES,
    SITE_NAME,
    PageMetadata,
    absolute_url,
)
from .render import render_head

__all__ = [
    "LANGUAGES",
    "DEFAULT_LANGUAGE",
    "SITE_NAME",
    "DEFAULT_OG_IMAGE",
    "PageMetadata",
    "absolute_url",
    "render_head",
]
