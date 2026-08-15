"""Petits utilitaires partages par les vues manga."""

from animetix_project.logging_config import get_logger

logger = get_logger("animetix.api")

# Un corps form-encoded (ou un client qui sérialise ses booléens à la main)
# livre des chaînes : `bool("false")` vaut True, ce qui inverse silencieusement
# la demande — un « marquer non lu » deviendrait un « marquer lu ».
_FALSY_STRINGS = frozenset({"false", "0", "", "none", "null", "off", "no"})


def parse_bool(value, default: bool) -> bool:
    if value is None:
        return default
    if isinstance(value, str):
        return value.strip().lower() not in _FALSY_STRINGS
    return bool(value)


def is_identifier(value) -> bool:
    """Vrai pour un entier utilisable comme clé primaire.

    `bool` hérite de `int` en Python, donc `isinstance(True, int)` est vrai :
    un corps JSON `{"category_ids": [true]}` passait la validation, puis Django
    convertissait `True` en `1` dans la requête — l'appelant se voyait affecter
    la catégorie n°1, qu'il n'avait jamais demandée. On rejette explicitement.
    """
    return isinstance(value, int) and not isinstance(value, bool)


def _serialize_link(link) -> dict:
    return {
        "tracker": link.tracker,
        "status": link.status,
        "remote_id": link.remote_id,
        "remote_title": link.remote_title,
        "remote_progress": link.remote_progress,
    }
