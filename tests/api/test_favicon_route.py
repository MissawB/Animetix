"""`/favicon.ico` a la racine : les navigateurs le demandent d'office sur toute
page sans `<link rel=icon>` (API, admin, sitemap, erreurs) et les robots aussi.
La route Django redirigeait vers `/static/animetix/img/logo/logo.png`, un chemin
qui n'a jamais existe dans le depot : 302 puis 404, pas d'icone."""

import os

import pytest
from django.conf import settings

pytestmark = pytest.mark.django_db


def test_favicon_redirects_to_a_file_that_exists(client):
    resp = client.get("/favicon.ico")
    assert resp.status_code == 302
    target = resp["Location"]
    assert target.startswith(
        settings.STATIC_URL
        if settings.STATIC_URL.startswith("/")
        else "/" + settings.STATIC_URL
    )
    relative = target.split("static/", 1)[1]
    # `frontend/public/` est copie tel quel dans `frontend/dist/`, qui est le
    # STATICFILES_DIRS : ce qui est dans public/ est servi sous /static/.
    public_dir = os.path.join(settings.PROJECT_ROOT, "frontend", "public")
    assert os.path.isfile(os.path.join(public_dir, relative)), target
