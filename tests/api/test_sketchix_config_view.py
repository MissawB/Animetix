"""`GET /game/sketchix/config/` : la page d'avant-partie lit ici les styles,
les modes et — surtout — quels styles sont calibrés pour la note IA. Aucune
facturation, aucun GPU : anonyme, throttle CPU."""

import pytest
from animetix.models import SketchixSubject
from core.domain.services import sketchix_room as sr
from core.domain.services.sketchix_scoring import BOUNDS
from django.core.files.base import ContentFile
from django.urls import reverse
from rest_framework.test import APIClient


def _ingest_one_manga_subject():
    return SketchixSubject.objects.create(
        kind="manga",
        title="One Piece",
        series_slug="one-piece",
        external_id="13",
        image=ContentFile(b"jpg", name="s.jpg"),
        rank=0,
        source_ref="one-piece/000.jpg#f0",
    )


@pytest.mark.django_db
def test_anonymous_gets_styles_modes_and_calibrated_styles():
    """Sans case ingérée, « Mangaka » n'est pas proposé : un salon sur ce
    style ne pourrait lancer aucune manche."""
    res = APIClient().get(reverse("api_sketchix_config"))
    assert res.status_code == 200
    body = res.json()
    assert body["styles"] == ["character", "poster"]
    assert body["modes"] == list(sr.MODES) == ["ai", "free"]
    # Mesure 3 (2026-09-18) : aucun style calibré, le jeu est en mode vote.
    assert body["ai_styles"] == []


@pytest.mark.django_db
def test_manga_style_appears_once_a_subject_exists(settings, tmp_path):
    settings.MEDIA_ROOT = str(tmp_path)
    _ingest_one_manga_subject()
    body = APIClient().get(reverse("api_sketchix_config")).json()
    assert body["styles"] == list(sr.STYLES) == ["character", "manga", "poster"]


@pytest.mark.django_db
def test_ai_styles_follow_the_bounds_table(monkeypatch):
    monkeypatch.setitem(BOUNDS, "poster", (0.2, 0.7))
    body = APIClient().get(reverse("api_sketchix_config")).json()
    assert body["ai_styles"] == ["poster"]
    assert set(body["ai_styles"]) <= set(body["styles"])


@pytest.mark.django_db
def test_ai_styles_never_list_a_style_without_content(monkeypatch):
    """`manga` calibré dans la table mais aucune case ingérée : il n'est ni
    dans `styles` ni dans `ai_styles` — le second reste un sous-ensemble."""
    monkeypatch.setitem(BOUNDS, "manga", (0.2, 0.7))
    body = APIClient().get(reverse("api_sketchix_config")).json()
    assert "manga" not in body["styles"]
    assert body["ai_styles"] == []
    assert set(body["ai_styles"]) <= set(body["styles"])


def test_config_view_is_a_cpu_game_view_without_billing():
    import inspect

    from animetix.api.games.base import CpuGameAPIView
    from animetix.api.games.sketchix import SketchixConfigView

    assert issubclass(SketchixConfigView, CpuGameAPIView)
    src = inspect.getsource(SketchixConfigView)
    assert "deduct_berrix(" not in src and "ensure_berrix(" not in src
