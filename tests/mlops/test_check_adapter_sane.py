"""Garde de sante d'un adaptateur PEFT, avant qu'il n'atteigne quiconque.

Le 2026-08-26, l'adaptateur public nex1ff/Qwen3.5-0.8B-finetuned-LoRA-adapters
s'est converti en GGUF et charge dans Ollama SANS AUCUNE ERREUR (code 0 partout)
puis a genere du charabia. La cause : 8 tenseurs entierement NaN dans
l'attention de la couche 7 (q, k, v, o -- matrices A et B), signature d'un pas
d'entrainement divergent sauvegarde tel quel. `convert_lora_to_gguf.py`,
`ollama create` et `ollama run` sont tous silencieux sur ce defaut : rien en
aval ne l'aurait signale sans ce garde.

Les fichiers safetensors de test sont fabriques a la volee dans tmp_path --
aucun binaire committe.
"""

import pathlib

import pytest
import torch
from safetensors.torch import save_file

from scripts.training.check_adapter_sane import scan_adapter


def _write_adapter(
    tmp_path: pathlib.Path, tensors: dict[str, torch.Tensor]
) -> pathlib.Path:
    adapter_dir = tmp_path / "adapter"
    adapter_dir.mkdir()
    save_file(tensors, str(adapter_dir / "adapter_model.safetensors"))
    return adapter_dir


def _clean_lora_tensors() -> dict[str, torch.Tensor]:
    """Un adaptateur plausible : lora_A non nul, lora_B non nul (l'init a zero
    a deja ete depassee par l'entrainement)."""
    return {
        "base_model.model.layers.7.self_attn.q_proj.lora_A.weight": torch.randn(
            16, 4096
        ),
        "base_model.model.layers.7.self_attn.q_proj.lora_B.weight": torch.randn(
            4096, 16
        )
        * 0.01,
    }


def test_a_clean_adapter_passes(tmp_path):
    adapter_dir = _write_adapter(tmp_path, _clean_lora_tensors())

    result = scan_adapter(adapter_dir)

    assert result["sane"] is True
    assert result["nan_tensors"] == []
    assert result["inf_tensors"] == []
    assert result["tensor_count"] == 2


def test_a_nan_tensor_fails_and_is_named(tmp_path):
    tensors = _clean_lora_tensors()
    poisoned_name = "base_model.model.layers.7.self_attn.q_proj.lora_A.weight"
    poisoned = tensors[poisoned_name].clone()
    poisoned[0, 0] = float("nan")
    poisoned[0, 1] = float("nan")
    tensors[poisoned_name] = poisoned
    adapter_dir = _write_adapter(tmp_path, tensors)

    result = scan_adapter(adapter_dir)

    assert result["sane"] is False
    names = [name for name, _count, _total in result["nan_tensors"]]
    assert poisoned_name in names
    nan_count = dict((name, count) for name, count, _total in result["nan_tensors"])[
        poisoned_name
    ]
    assert nan_count == 2


def test_multiple_nan_tensors_are_all_named(tmp_path):
    """La panne reelle touchait 8 tenseurs (q, k, v, o x A, B) sur la meme
    couche : le rapport doit tous les nommer, pas seulement le premier trouve."""
    tensors = {
        "layers.7.self_attn.q_proj.lora_A.weight": torch.full((4, 4), float("nan")),
        "layers.7.self_attn.k_proj.lora_A.weight": torch.full((4, 4), float("nan")),
        "layers.7.self_attn.v_proj.lora_B.weight": torch.randn(4, 4),
    }
    adapter_dir = _write_adapter(tmp_path, tensors)

    result = scan_adapter(adapter_dir)

    assert result["sane"] is False
    names = {name for name, _count, _total in result["nan_tensors"]}
    assert names == {
        "layers.7.self_attn.q_proj.lora_A.weight",
        "layers.7.self_attn.k_proj.lora_A.weight",
    }


def test_an_inf_tensor_fails_and_is_named(tmp_path):
    tensors = _clean_lora_tensors()
    poisoned_name = "base_model.model.layers.7.self_attn.q_proj.lora_B.weight"
    poisoned = tensors[poisoned_name].clone()
    poisoned[0, 0] = float("inf")
    tensors[poisoned_name] = poisoned
    adapter_dir = _write_adapter(tmp_path, tensors)

    result = scan_adapter(adapter_dir)

    assert result["sane"] is False
    names = [name for name, _count, _total in result["inf_tensors"]]
    assert poisoned_name in names


def test_a_fully_zero_lora_b_warns_without_failing(tmp_path):
    """PEFT initialise lora_B a zero par construction : un lora_B nul en fin
    d'entrainement peut etre une adaptation neutre, legitime. Ce n'est pas un
    echec."""
    tensors = {
        "layers.3.mlp.gate_proj.lora_A.weight": torch.randn(16, 4096),
        "layers.3.mlp.gate_proj.lora_B.weight": torch.zeros(4096, 16),
    }
    adapter_dir = _write_adapter(tmp_path, tensors)

    result = scan_adapter(adapter_dir)

    assert result["sane"] is True
    zero_names = [name for name, _total, _kind in result["zero_tensors"]]
    assert "layers.3.mlp.gate_proj.lora_B.weight" in zero_names
    kind = dict((n, k) for n, _t, k in result["zero_tensors"])[
        "layers.3.mlp.gate_proj.lora_B.weight"
    ]
    assert kind == "lora_B"


def test_a_fully_zero_lora_a_is_flagged_as_suspect(tmp_path):
    """lora_A nul annule l'entree de la couche : contrairement a lora_B, ce
    n'est pas ce que fait l'initialisation PEFT -- suspect, mais toujours en
    avertissement (l'humain tranche)."""
    tensors = {
        "layers.3.mlp.gate_proj.lora_A.weight": torch.zeros(16, 4096),
        "layers.3.mlp.gate_proj.lora_B.weight": torch.randn(4096, 16),
    }
    adapter_dir = _write_adapter(tmp_path, tensors)

    result = scan_adapter(adapter_dir)

    assert result["sane"] is True
    kind = dict((n, k) for n, _t, k in result["zero_tensors"])[
        "layers.3.mlp.gate_proj.lora_A.weight"
    ]
    assert kind == "lora_A"


def test_nan_takes_priority_over_the_zero_warning(tmp_path):
    """Un tenseur NaN ne doit pas AUSSI se retrouver dans zero_tensors : un
    NaN n'est de toute facon jamais egal a 0, mais le contrat doit rester
    explicite pour ne pas dupliquer le signal."""
    tensors = {
        "layers.7.self_attn.q_proj.lora_A.weight": torch.full((4, 4), float("nan")),
    }
    adapter_dir = _write_adapter(tmp_path, tensors)

    result = scan_adapter(adapter_dir)

    assert result["nan_tensors"]
    assert result["zero_tensors"] == []


def test_missing_safetensors_file_raises(tmp_path):
    empty_dir = tmp_path / "not-an-adapter"
    empty_dir.mkdir()

    with pytest.raises(FileNotFoundError):
        scan_adapter(empty_dir)


def test_cli_exits_1_on_nan(tmp_path, capsys):
    import sys

    from scripts.training.check_adapter_sane import main

    tensors = _clean_lora_tensors()
    poisoned_name = "base_model.model.layers.7.self_attn.q_proj.lora_A.weight"
    poisoned = tensors[poisoned_name].clone()
    poisoned[0, 0] = float("nan")
    tensors[poisoned_name] = poisoned
    adapter_dir = _write_adapter(tmp_path, tensors)

    old_argv = sys.argv
    sys.argv = ["check_adapter_sane.py", str(adapter_dir)]
    try:
        exit_code = main()
    finally:
        sys.argv = old_argv

    captured = capsys.readouterr()
    assert exit_code == 1
    assert poisoned_name in captured.out
    assert "REJETE" in captured.out


def test_cli_exits_0_on_clean_adapter(tmp_path, capsys):
    import sys

    from scripts.training.check_adapter_sane import main

    adapter_dir = _write_adapter(tmp_path, _clean_lora_tensors())

    old_argv = sys.argv
    sys.argv = ["check_adapter_sane.py", str(adapter_dir)]
    try:
        exit_code = main()
    finally:
        sys.argv = old_argv

    assert exit_code == 0


# --- Un lora_B nul ne veut pas dire la meme chose avant et apres -----------
#
# PEFT initialise `lora_B` a zero par construction : l'adaptation est neutre a
# l'init. Un `lora_B` nul est donc un avertissement legitime sur un adaptateur
# FRAICHEMENT INITIALISE. Apres entrainement, TOUS les `lora_B` nuls veulent
# dire autre chose : l'adaptateur n'a rien appris. Il se convertit, se charge,
# repond -- exactement comme la base, sans que rien ne le signale. Le garde
# doit exposer de quoi distinguer les deux cas, et le script d'entrainement
# doit s'en servir.


def _all_zero_lora_b() -> dict[str, torch.Tensor]:
    return {
        "layers.0.self_attn.q_proj.lora_A.weight": torch.randn(16, 64),
        "layers.0.self_attn.q_proj.lora_B.weight": torch.zeros(64, 16),
        "layers.1.mlp.gate_proj.lora_A.weight": torch.randn(16, 64),
        "layers.1.mlp.gate_proj.lora_B.weight": torch.zeros(64, 16),
    }


def test_an_adapter_whose_lora_b_are_all_zero_is_reported_as_inert(tmp_path):
    result = scan_adapter(_write_adapter(tmp_path, _all_zero_lora_b()))

    assert result["lora_b_count"] == 2
    assert result["lora_b_zero_count"] == 2
    assert result["all_lora_b_zero"] is True
    # Toujours pas un NaN : l'adaptateur est mathematiquement valide, juste
    # sans effet. Les deux verdicts restent distincts.
    assert result["sane"] is True


def test_one_non_zero_lora_b_is_enough_to_prove_something_was_learned(tmp_path):
    tensors = _all_zero_lora_b()
    tensors["layers.1.mlp.gate_proj.lora_B.weight"] = torch.randn(64, 16) * 0.01
    result = scan_adapter(_write_adapter(tmp_path, tensors))

    assert result["lora_b_zero_count"] == 1
    assert result["all_lora_b_zero"] is False


def test_an_adapter_without_any_lora_b_is_not_called_inert(tmp_path):
    """Aucun `lora_B` du tout : le fichier n'est pas un adaptateur LoRA, ou ses
    tenseurs portent une autre convention. Repondre « inerte » serait un
    diagnostic invente."""
    tensors = {"some.other.weight": torch.randn(4, 4)}
    result = scan_adapter(_write_adapter(tmp_path, tensors))

    assert result["lora_b_count"] == 0
    assert result["all_lora_b_zero"] is False


def _run_cli(adapter_dir, *extra) -> int:
    import sys

    from scripts.training.check_adapter_sane import main

    old_argv = sys.argv
    sys.argv = ["check_adapter_sane.py", str(adapter_dir), *extra]
    try:
        return main()
    finally:
        sys.argv = old_argv


def test_cli_exits_1_on_an_inert_adapter_only_when_told_it_was_trained(
    tmp_path, capsys
):
    adapter_dir = _write_adapter(tmp_path, _all_zero_lora_b())

    assert _run_cli(adapter_dir) == 0, (
        "sans --trained, un lora_B nul reste un avertissement : c'est l'etat "
        "normal d'un adaptateur fraichement initialise."
    )
    capsys.readouterr()

    assert _run_cli(adapter_dir, "--trained") == 1
    out = capsys.readouterr().out
    assert "lora_B" in out
    assert "appris" in out.lower() or "inerte" in out.lower()


def test_cli_stays_green_on_a_trained_adapter_that_learned(tmp_path):
    assert _run_cli(_write_adapter(tmp_path, _clean_lora_tensors()), "--trained") == 0
