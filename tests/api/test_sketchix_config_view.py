"""`GET /game/sketchix/config/` : la page d'avant-partie lit ici les styles,
les modes et — surtout — quels styles sont calibrés pour la note IA. Aucune
facturation, aucun GPU : anonyme, throttle CPU."""

import pytest
from core.domain.services import sketchix_room as sr
from core.domain.services.sketchix_scoring import BOUNDS
from django.urls import reverse
from rest_framework.test import APIClient


@pytest.mark.django_db
def test_anonymous_gets_styles_modes_and_calibrated_styles():
    res = APIClient().get(reverse("api_sketchix_config"))
    assert res.status_code == 200
    body = res.json()
    assert body["styles"] == list(sr.STYLES) == ["character", "manga", "poster"]
    assert body["modes"] == list(sr.MODES) == ["ai", "free"]
    assert body["ai_styles"] == ["character"]


@pytest.mark.django_db
def test_ai_styles_follow_the_bounds_table(monkeypatch):
    monkeypatch.setitem(BOUNDS, "poster", (0.2, 0.7))
    body = APIClient().get(reverse("api_sketchix_config")).json()
    assert body["ai_styles"] == ["character", "poster"]
    assert set(body["ai_styles"]) <= set(body["styles"])


def test_config_view_is_a_cpu_game_view_without_billing():
    import inspect

    from animetix.api.games.base import CpuGameAPIView
    from animetix.api.games.sketchix import SketchixConfigView

    assert issubclass(SketchixConfigView, CpuGameAPIView)
    src = inspect.getsource(SketchixConfigView)
    assert "deduct_berrix(" not in src and "ensure_berrix(" not in src
