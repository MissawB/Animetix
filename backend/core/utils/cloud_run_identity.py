"""Jeton d'identite Google pour appeler un service Cloud Run ferme a `allUsers`.

UN SEUL module pour TOUS les appelants du brain. Le 2026-09-11, la premiere
bascule IAM du service GPU a ete annulee au bout de quatre minutes : seul
`BrainAPIAdapter` portait le jeton, et la couche `backend/pipeline/` -- qui
appelle le brain avec ses propres clients HTTP -- a pris un 403 sur
`POST /generate`. Sept scripts construisaient chacun leur dict
`{"X-API-Key": ...}`. Ils passent desormais tous par :func:`brain_headers`.

Le `X-API-Key` applicatif reste : il dit QUI parle a l'application. Le jeton
dit qui a le droit de reveiller le service. Deux questions differentes.

Le cache est indexe par AUDIENCE : le brain expose deux URL (texte et vision)
et Cloud Run verifie l'audience, donc un jeton emis pour l'une est rejete par
l'autre.
"""

from __future__ import annotations

import logging
import os
import time
from typing import Dict, Optional
from urllib.parse import urlsplit, urlunsplit

logger = logging.getLogger("animetix.cloud_run_identity")

_TOKEN_CACHE: Dict[str, tuple] = {}
# 50 min : les jetons Google valent 1 h, on renouvelle avant la falaise sans
# relire l'expiration reelle, qui demanderait de decoder le JWT.
_TOKEN_TTL_SECONDS = 3000
# Duree du cache NEGATIF, quand aucun jeton n'est disponible. Court : un
# hoquet du serveur de metadonnees ne doit pas condamner l'audience pour la
# duree d'un jeton. Mais present : sans lui, chaque appel repaie le delai
# d'attente la ou il n'y a pas de serveur de metadonnees -- mesure, la suite
# du brain passait de 84 s a plus de 600 s.
_NEGATIVE_TTL_SECONDS = 60


def _on_cloud_run() -> bool:
    """Cloud Run pose `K_SERVICE` sur ses services et `CLOUD_RUN_JOB` sur ses
    jobs. Les deux comptent : ce sont les jobs qui ont pris le 403.

    Ailleurs il n'y a pas de serveur de metadonnees, et l'interroger coute un
    delai d'attente complet : on ne tente rien.
    """
    return bool(os.getenv("K_SERVICE") or os.getenv("CLOUD_RUN_JOB"))


def _fetch_id_token(audience: str) -> str:
    """Le seul point d'appel a google-auth, isole pour rester remplacable.

    Import local : le module doit s'importer meme la ou google-auth n'est pas
    installe (outillage, tests hors image web).
    """
    from google.auth.transport.requests import Request
    from google.oauth2 import id_token

    return id_token.fetch_id_token(Request(), audience)


def identity_token(audience: str) -> Optional[str]:
    """Jeton pour `audience`, ou ``None`` s'il n'y en a pas a avoir.

    ``None`` n'est pas une erreur : en local le brain n'est pas protege par
    IAM. En production, un en-tete absent devient un 403 visible de Cloud
    Run -- ce qui vaut mieux qu'une exception qui ferait tomber toute la
    generation sur un hoquet du serveur de metadonnees.
    """
    if not _on_cloud_run():
        return None
    now = time.time()
    cached = _TOKEN_CACHE.get(audience)
    if cached is not None and cached[1] > now:
        return cached[0]
    try:
        token = _fetch_id_token(audience)
    except Exception:
        logger.debug("Pas de jeton d'identite pour %s", audience, exc_info=True)
        _TOKEN_CACHE[audience] = (None, now + _NEGATIVE_TTL_SECONDS)
        return None
    _TOKEN_CACHE[audience] = (token, now + _TOKEN_TTL_SECONDS)
    return token


def service_audience(url: str) -> str:
    """Racine du service (`scheme://hote`), sans chemin ni parametres.

    Cloud Run valide l'audience contre l'URL du service : un appelant qui
    passe `.../generate` doit obtenir un jeton pour la racine.
    """
    parts = urlsplit(url)
    return urlunsplit((parts.scheme, parts.netloc, "", "", ""))


def brain_headers(api_key: Optional[str], url: str) -> Dict[str, str]:
    """Les en-tetes pour appeler le brain a `url` : cle applicative + jeton.

    C'est la fonction que TOUT appelant du brain doit utiliser, adaptateur
    comme scripts de pipeline. Un dict `{"X-API-Key": ...}` construit a la
    main est un futur 403.
    """
    headers: Dict[str, str] = {"X-API-Key": api_key} if api_key else {}
    if url:
        token = identity_token(service_audience(url))
        if token:
            headers["Authorization"] = f"Bearer {token}"
    return headers
