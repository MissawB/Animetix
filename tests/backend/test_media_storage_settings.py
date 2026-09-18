"""Le storage média de prod doit pouvoir signer ses URL sans clé privée.

Constaté le 2026-09-18 en branchant le bucket `animetix-media` : l'écriture
passait, mais `default_storage.url()` levait « you need a private key to sign
credentials » — sur Cloud Run l'identité est un jeton de métadonnées, pas une
clé de compte de service. django-storages sait signer par l'API IAM signBlob
(`GS_IAM_SIGN_BLOB`), mais il faut le lui dire. Sans ça, chaque `image.url`
d'un `SketchixSubject` (bucket privé, URL signée) est une 500.

Ce test lit les REGLAGES tels que settings.py les compose en production, pas
le module importé par la suite de tests (qui tourne en test_settings, sur le
système de fichiers).
"""

import importlib
import os
from unittest.mock import patch


def _prod_settings(env):
    """Recharge animetix_project.settings avec un environnement de prod."""
    base = {
        "DJANGO_ENV": "production",
        "DJANGO_SECRET_KEY": "x" * 50,
        "LLM_API_KEY": "not-the-dev-key-" + "y" * 20,
        "LLM_API_URL": "https://brain.example",
        "DATABASE_URL": "sqlite:///tmp-prod-settings.db",
        "ALLOWED_HOSTS": "*",
    }
    with patch.dict(os.environ, {**base, **env}, clear=False):
        import animetix_project.settings as s

        return importlib.reload(s)


def test_production_media_storage_signs_urls_through_iam():
    s = _prod_settings({"GS_BUCKET_NAME": "animetix-media"})
    opts = s.STORAGES["default"]["OPTIONS"]
    assert s.STORAGES["default"]["BACKEND"].endswith("GoogleCloudStorage")
    assert opts["bucket_name"] == "animetix-media"
    assert (
        opts.get("iam_sign_blob") is True
    ), "sans iam_sign_blob, .url() exige une clé privée que Cloud Run n'a pas"
    assert opts.get("querystring_auth", True) is True, "bucket privé : URL signées"


def test_production_without_a_media_bucket_is_loud_not_a_none_bucket():
    """Avant le 2026-09-18, IS_PRODUCTION forçait le backend GCS avec
    `bucket_name=None` : la première écriture d'image (avatar, Sketchix)
    aurait échoué avec un message obscur. Un bucket manquant en prod doit
    être dit clairement au démarrage."""
    import pytest

    with pytest.raises(Exception, match="GS_BUCKET_NAME"):
        _prod_settings({"GS_BUCKET_NAME": ""})
