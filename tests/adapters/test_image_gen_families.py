"""Les familles de génération d'image et leur échantillonnage (essai du 2026-09-21)."""

from adapters.inference.image_gen_mixin import diffusion_family, sampling_for
from core.utils.local_models import gpu_cost_mb


def test_recent_flow_transformers_are_the_dit_family():
    assert diffusion_family("black-forest-labs/FLUX.2-klein-4B") == "dit"
    assert diffusion_family("Tongyi-MAI/Z-Image-Turbo") == "dit"
    assert diffusion_family("Qwen/Qwen-Image") == "dit"
    assert diffusion_family("black-forest-labs/FLUX.1-schnell") == "flux1"
    assert diffusion_family("stabilityai/sdxl-turbo") == "turbo"
    assert diffusion_family("runwayml/stable-diffusion-v1-5") == "sd"


def test_sampling_follows_each_model_card():
    assert sampling_for("black-forest-labs/FLUX.2-klein-4B") == (4, 1.0)
    assert sampling_for("Tongyi-MAI/Z-Image-Turbo") == (9, 0.0)
    assert sampling_for("black-forest-labs/FLUX.1-schnell") == (4, 0.0)
    assert sampling_for("stabilityai/sd-turbo") == (1, 0.0)
    assert sampling_for("stabilityai/stable-diffusion-3.5-medium") == (30, 7.5)


def test_both_trial_models_have_a_vram_cost_before_being_loaded():
    # Sans ligne dans GPU_COSTS_MB, le bail lève KeyError au premier chargement.
    assert gpu_cost_mb("black-forest-labs/FLUX.2-klein-4B") == 14_000
    assert gpu_cost_mb("Tongyi-MAI/Z-Image-Turbo") == 16_000


def test_vae_tiling_is_optional():
    from types import SimpleNamespace

    from adapters.inference.image_gen_mixin import _enable_vae_tiling

    calls = []
    _enable_vae_tiling(SimpleNamespace(enable_vae_tiling=lambda: calls.append(1)))
    _enable_vae_tiling(SimpleNamespace())  # Flux2KleinPipeline : rien, pas d'erreur
    assert calls == [1]
