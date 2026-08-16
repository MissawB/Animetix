import copy

import pytest
from animetix.seo.metadata import PageMetadata
from animetix.seo.render import inject

SHELL = '<!DOCTYPE html>\n<html lang="fr">\n  <head>\n    <title>Animetix</title>\n  </head>\n  <body></body>\n</html>'


@pytest.fixture(autouse=True)
def _clear_seo_cache():
    """Le cache LocMem est partagé par le processus pytest : sans ce vidage,
    une PageMetadata mise en cache par un test est servie à un autre, sur une
    base réinitialisée entre-temps."""
    from django.core.cache import cache

    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def spa_shell(tmp_path, settings):
    """Fournit un `index.html` au chargeur de gabarits.

    `TEMPLATES[0]["DIRS"]` pointe sur `frontend/dist`, qui est un ARTEFACT DE
    BUILD : absent de tout checkout frais, donc de la CI comme d'un worktree.
    Sans cette fixture, tout test passant par `spa_view` lève
    `TemplateDoesNotExist` — un échec d'environnement qu'on prendrait pour un
    échec de code. Django réinitialise ses moteurs sur le signal
    `setting_changed`, il n'y a rien à vider à la main.
    """
    (tmp_path / "index.html").write_text(SHELL, encoding="utf-8")
    templates = copy.deepcopy(settings.TEMPLATES)
    templates[0]["DIRS"] = [str(tmp_path)]
    settings.TEMPLATES = templates


def _meta():
    return PageMetadata(
        title="T",
        description="D",
        canonical="https://animetix.xyz/en/explore/",
        alternates={},
    )


def test_the_block_lands_inside_the_head():
    out = inject(SHELL, _meta(), "en")
    assert out.index('data-seo="server"') < out.index("</head>")


def test_the_html_lang_attribute_follows_the_url_language():
    assert '<html lang="en">' in inject(SHELL, _meta(), "en")
    assert '<html lang="fr">' not in inject(SHELL, _meta(), "en")


def test_a_shell_without_a_head_marker_is_served_untouched():
    broken = "<html><body>no head here</body></html>"
    assert inject(broken, _meta(), "fr") == broken


def test_a_failure_inside_the_block_never_costs_the_page(monkeypatch):
    monkeypatch.setattr(
        "animetix.seo.render.render_head",
        lambda meta: (_ for _ in ()).throw(RuntimeError("boom")),
    )
    assert inject(SHELL, _meta(), "fr") == SHELL


@pytest.mark.django_db
def test_the_spa_response_carries_exactly_one_title(client, spa_shell):
    body = client.get("/fr/explore/").content.decode()
    assert body.count("<title") == 1


@pytest.mark.django_db
def test_a_private_route_is_served_noindex(client, spa_shell):
    body = client.get("/fr/notifications/").content.decode()
    assert 'name="robots" content="noindex,follow"' in body


@pytest.mark.django_db
def test_a_real_work_is_announced_with_its_own_title_and_cover(client, spa_shell):
    from animetix.models.catalog import MediaItem

    MediaItem.objects.create(
        external_id="21",
        media_type="Anime",
        title="One Piece",
        synopsis_fr="Un équipage de pirates.",
        image_url="https://cdn.example.org/onepiece.jpg",
    )
    body = client.get("/fr/media/Anime/21/").content.decode()
    assert 'property="og:title" content="One Piece — Animetix"' in body
    assert 'property="og:image" content="https://cdn.example.org/onepiece.jpg"' in body
