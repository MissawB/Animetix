"""Le dimensionnement d'animetix-llm est un budget VRAM, pas une préférence.

qwen3.8:27b + guardrail = ~20.0 GiB sur les 22.0 GiB de la L4. Changer de type
de GPU ou de région casse ce budget en silence : le service démarrerait et
retomberait sur CPU, ou ne trouverait pas de carte du tout.
"""

import pathlib

import yaml

ROOT = pathlib.Path(__file__).resolve().parents[2]
CONFIG = yaml.safe_load(
    (ROOT / "deploy" / "deployments.yaml").read_text(encoding="utf-8")
)
LLM = CONFIG["gcp_services"]["llm"]


def test_service_runs_on_an_l4_in_a_region_that_has_one():
    assert LLM["gpu"] == 1
    assert LLM["gpu_type"] == "nvidia-l4"
    # europe-west1 sert la L4 ; le Blackwell n'y est PAS disponible et imposerait
    # de toute façon un plancher de 20 CPU / 80 GiB.
    assert LLM["region"] == "europe-west1"


def test_instance_is_sized_to_stream_18gb_of_weights():
    assert LLM["cpu"] == 8
    assert LLM["memory"] == "32Gi"


def test_service_scales_to_zero():
    """Le GPU coûte ~200 $/mois quand il ne dort pas. min_instances > 0 le
    facturerait en continu pour un service sans trafic."""
    assert LLM["min_instances"] == 0


def test_manifest_does_not_pin_the_served_tag():
    """C'est cette dérive manifeste/image qui a produit la panne `qwen3.5:9b` :
    Ollama 404 sur un tag non baké pendant que /health répondait "online".
    Le tag servi a une source de vérité unique : local_models.LLM_OLLAMA_MODEL."""
    assert "LLM_MODEL_NAME" not in LLM["env_vars"]


def test_api_key_is_a_mounted_secret_not_an_env_var():
    assert any(s.startswith("LLM_API_KEY=") for s in LLM["secrets"])
    assert "LLM_API_KEY" not in LLM["env_vars"]
