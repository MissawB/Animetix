"""Gardes statiques sur la recette d'entraînement.

Aucun de ces pièges ne lève d'erreur à l'exécution : ils produisent un
adaptateur qui s'entraîne proprement et que personne ne peut servir. C'est
exactement ce qui s'est passé en juillet.
"""

import pathlib
import re

SCRIPT = (
    pathlib.Path(__file__).resolve().parents[2]
    / "scripts"
    / "training"
    / "train_otaku_qwen38.py"
).read_text(encoding="utf-8")


def test_trains_on_the_base_the_image_actually_serves():
    """Un LoRA est lié à l'architecture de sa base. En juillet, l'adaptateur
    publié visait Qwen2.5-7B alors que le produit servait autre chose : il ne
    pouvait être chargé nulle part."""
    assert 'BASE_MODEL = os.getenv("BASE_MODEL", "Qwen/Qwen3.8-27B")' in SCRIPT


def test_the_hub_repo_names_the_base_it_belongs_to():
    """`otaku-qwen-7b-adapter` contenait un LoRA sur une base qui n'était pas
    celle du nom. Le dépôt doit être honnête."""
    assert "otaku-qwen38-27b-adapter" in SCRIPT


def test_lora_targets_the_language_tower_only():
    """Cette base est multimodale. Les blocs vision utilisent des noms fusionnés
    (`qkv`, `proj`, `linear_fc*`) ; les matcher entraînerait l'encodeur visuel
    au passage, sans que rien ne le signale."""
    for module in (
        "q_proj",
        "k_proj",
        "v_proj",
        "o_proj",
        "gate_proj",
        "up_proj",
        "down_proj",
    ):
        assert f'"{module}"' in SCRIPT
    for forbidden in ('"qkv"', '"linear_fc1"', '"linear_fc2"'):
        assert forbidden not in SCRIPT


def test_model_init_kwargs_is_on_the_config_not_the_trainer():
    """Dans TRL courant, le passer à SFTTrainer lève TypeError. Le piège a déjà
    coûté une session.

    Les deux moitiés comptent : n'assertir que la présence dans la tranche
    config laissait passer la panne exacte que ce docstring nomme — le kwarg
    présent AUSSI sur le trainer."""
    config_block = SCRIPT[SCRIPT.index("SFTConfig(") : SCRIPT.index("peft_config")]
    assert "model_init_kwargs" in config_block
    trainer_block = SCRIPT[
        SCRIPT.index("SFTTrainer(") : SCRIPT.index("trainer.train()")
    ]
    assert (
        "model_init_kwargs" not in trainer_block
    ), "model_init_kwargs est passé à SFTTrainer : TypeError au démarrage."


def test_the_sequence_length_is_capped_at_what_the_image_serves():
    """Sans `max_length` explicite, un exemple long peut faire déborder la
    mémoire d'un 27B QLoRA plusieurs heures après le départ. Et la borne n'est
    pas arbitraire : l'image sert `num_ctx 4096` (garde du budget VRAM,
    256 KiB par token) — entraîner au-delà apprendrait des longueurs que le
    service ne peut pas reproduire."""
    config_block = SCRIPT[SCRIPT.index("SFTConfig(") : SCRIPT.index("peft_config")]
    trained = re.search(r"max_length=(?P<value>\d+)", config_block)
    assert trained, "aucun max_length : la mémoire dépend de l'exemple le plus long"
    dockerfile = (
        pathlib.Path(__file__).resolve().parents[2] / "deploy" / "Dockerfile.llm"
    ).read_text(encoding="utf-8")
    served = re.search(r"PARAMETER num_ctx (?P<value>\d+)", dockerfile)
    assert served, "num_ctx a disparu de Dockerfile.llm"
    assert trained.group("value") == served.group("value")


def test_hf_token_is_read_explicitly():
    """Le CLI `hf` est authentifié en svc-n8n (lecture seule) ; le jeton
    d'écriture MissawB ne vit que dans l'environnement. S'appuyer sur
    l'authentification par défaut fait échouer le push APRÈS les heures payées."""
    assert re.search(
        r'os\.environ\[\s*"HF_TOKEN"\s*\]|os\.getenv\(\s*"HF_TOKEN"', SCRIPT
    )
    assert "hub_token" in SCRIPT


def test_a_smoke_mode_exists_and_is_opt_in():
    """`max_steps=100` en dur avait fait de CHAQUE run un test de fumée. Le mode
    doit exister — le probe de la Task 1 s'en sert — mais rester opt-in."""
    assert 'SMOKE = os.getenv("SMOKE"' in SCRIPT
    assert "max_steps=5 if SMOKE else -1" in SCRIPT


def test_the_documented_launch_installs_the_declared_dependencies():
    """Les dépendances vivent dans un bloc PEP 723 (`# /// script`), que SEUL
    `uv run` honore. Le docstring documentait `python scripts/training/...` :
    sur une machine louée fraîche, ce lancement meurt en
    `ModuleNotFoundError: torch` — après le pull de 18 Go du probe."""
    assert "# /// script" in SCRIPT, "les dépendances ne sont plus déclarées"
    start = SCRIPT.index('"""')
    docstring = SCRIPT[start : SCRIPT.index('"""', start + 3)]
    assert "uv run scripts/training/train_otaku_qwen38.py" in docstring
    assert "python scripts/training/train_otaku_qwen38.py" not in docstring


def test_the_adapter_is_written_to_disk_unconditionally():
    """Sans `save_model()` inconditionnel, RIEN n'écrit l'adaptateur en mode
    fumée (`max_steps=5` avec `save_steps=250` ne produit aucun checkpoint) et
    la conversion GGUF du probe échoue APRÈS le pull de 18 Go, le chargement
    GPU et les ~54 Go de safetensors. Sur le run réel, c'est le filet du push :
    un 401 à la publication ne doit pas réduire 25 h payées au dernier
    checkpoint à 250 pas."""
    tail = SCRIPT[SCRIPT.index("trainer.train()") :]
    assert "trainer.save_model()" in tail, "aucun save_model() après train()"
    save = tail.index("trainer.save_model()")
    push = tail.index("trainer.push_to_hub()")
    assert save < push, "le save doit précéder le push, pas en dépendre"
    # Rien de conditionnel entre la fin de l'entraînement et l'écriture sur
    # disque : c'est CE point qui a manqué, pas la présence de l'appel.
    between = tail[len("trainer.train()") : save]
    assert "if " not in between, (
        "save_model() est repassé sous condition : en mode fumée l'adaptateur "
        "ne serait plus écrit."
    )


def test_a_held_out_split_is_reserved_for_the_evaluation_gate():
    """La barrière d'évaluation de la Task 3 a besoin d'exemples que le modèle
    n'a jamais vus. Une graine fixe rend la découpe reproductible."""
    assert "train_test_split" in SCRIPT
    assert "seed=42" in SCRIPT


def test_the_held_out_split_is_persisted_where_the_gate_can_read_it():
    """Le split partait dans l'`eval_dataset` de TRL et n'était persisté nulle
    part : une fois le run terminé, ces ~788 exemples n'existaient plus pour
    personne, et la barrière retombait sur 3 questions codées en dur."""
    assert 'HELD_OUT_PATH = os.getenv("HELD_OUT_PATH"' in SCRIPT
    tail = SCRIPT[SCRIPT.index("train_test_split") :]
    assert "open(HELD_OUT_PATH" in tail, "le jeu retenu n'est écrit nulle part"
    assert "json.dumps" in tail


def test_the_gate_reads_the_file_the_training_writes():
    """Deux constantes, deux fichiers : sans garde elles divergent, et la
    barrière chercherait un jeu retenu que rien ne produit."""
    evaluator = (
        pathlib.Path(__file__).resolve().parents[2]
        / "scripts"
        / "training"
        / "evaluate_otaku_adapter.py"
    ).read_text(encoding="utf-8")
    produced = re.search(
        r'HELD_OUT_PATH = os\.getenv\(\s*"HELD_OUT_PATH",\s*"(?P<path>[^"]+)"', SCRIPT
    )
    consumed = re.search(r'HELD_OUT_DEFAULT = "(?P<path>[^"]+)"', evaluator)
    assert produced and consumed
    assert produced.group("path") == consumed.group("path")
