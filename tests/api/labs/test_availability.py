"""Le hub et les pages lourdes lisent ICI si un lab peut être servi.
Statique : aucun modèle n'est chargé, on lit le registre de capacités.

Les ids et capacités ci-dessous sont ceux de la correction R13 (le brief
d'origine avait devine les ids du hub ; ce sont les vrais, lus dans
`labHubData.ts`, et les capacites sont celles des services que chaque vue de
lab appelle réellement)."""

import re
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from animetix.api.labs.availability import LAB_REQUIREMENTS
from animetix.containers import get_container
from core.ports.inference_port import InferencePort
from django.core.cache import cache
from django.urls import reverse
from rest_framework.test import APIClient

HUB = (
    Path(__file__).resolve().parents[3]
    / "frontend"
    / "src"
    / "pages"
    / "labs"
    / "labHubData.ts"
)

HEAVY_HUB_IDS = {
    "manga",
    "manga-voice",
    "audio",
    "voice-lab",
    "soundscape",
    "speech-to-speech",
    "spatial",
    "cinematic",
    "video",
}


def test_every_heavy_hub_entry_declares_its_capabilities():
    """Chaque id lourd declare doit exister dans le hub (une coquille dans une
    clé rougit ici) ET l'ensemble déclaré doit être exactement l'ensemble
    lourd voulu — ni un id de moins (silencieusement disponible sans garde),
    ni un id de trop (un lab léger promu à tort au rang « lourd »)."""
    ids = set(re.findall(r"id: '([a-z0-9-]+)'", HUB.read_text(encoding="utf-8")))
    assert (
        set(LAB_REQUIREMENTS) <= ids
    ), f"labs declares absents du hub : {sorted(set(LAB_REQUIREMENTS) - ids)}"
    assert set(LAB_REQUIREMENTS) == HEAVY_HUB_IDS


def test_every_required_capability_is_a_real_inference_port_method():
    """Une coquille dans un nom de capacité (`LAB_REQUIREMENTS`) rendrait ce
    lab silencieusement « Indisponible » pour tout le monde, pour toujours
    (M2 de la revue finale) : `capable_of` ne trouverait jamais le moteur."""
    for lab, capabilities in LAB_REQUIREMENTS.items():
        for name in capabilities:
            assert hasattr(
                InferencePort, name
            ), f"{lab} declare la capacite '{name}', absente de InferencePort"


@pytest.fixture
def engine():
    cache.delete("labs:availability:v1")
    m = MagicMock()
    container = get_container()
    container.inference.inference_engine.override(m)
    yield m
    container.inference.inference_engine.reset_last_overriding()
    cache.delete("labs:availability:v1")


@pytest.mark.django_db
def test_a_capability_without_engine_makes_the_lab_unavailable_with_a_reason(engine):
    engine.capable_of.side_effect = lambda name: name != "clone_voice"
    r = APIClient().get(reverse("api_labs_availability"))
    assert r.status_code == 200
    assert r.data["voice-lab"] == {
        "available": False,
        "reason": "aucun moteur configure pour clone_voice",
    }
    assert r.data["spatial"]["available"] is True
