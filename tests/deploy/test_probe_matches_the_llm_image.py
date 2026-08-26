"""Le probe doit mesurer CE QUE L'IMAGE SERT, pas une approximation.

Le probe existe pour rendre un verdict qui engage 25 h de GPU. Trois façons de
le rendre faux sans qu'aucune commande n'échoue :

- il installe une AUTRE version d'Ollama que `deploy/Dockerfile.llm` (les deux
  valeurs étaient dupliquées à la main, avec pour seul lien un commentaire
  « doit rester egal a Dockerfile.llm ») ;
- il valide un AUTRE tag de base que celui baké ;
- il écrit un Modelfile SANS `TEMPLATE` ni `PARAMETER stop`, alors qu'un
  Modelfile dérivé n'en hérite pas. Sans cadre ChatML, le modèle génère jusqu'au
  bout de sa fenêtre — et le troisième critère du verdict est « produit du texte
  cohérent ». Un adaptateur sain se lirait rouge. Ce dépôt a déjà payé ce piège
  sur le brain (cf. Dockerfile.llm, bloc `TEMPLATE et PARAMETER stop ne sont PAS
  décoratifs`).

Sur le modèle de `test_llm_model_tag_is_baked.py` : on lit les valeurs COMMITÉES
par regex, sans rien exécuter.
"""

import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[2]
DOCKERFILE = ROOT / "deploy" / "Dockerfile.llm"
PROBE = ROOT / "scripts" / "training" / "probe_ollama_adapter.sh"
EXPORT = ROOT / "scripts" / "training" / "export_otaku_adapter.sh"
EVALUATOR = ROOT / "scripts" / "training" / "evaluate_otaku_adapter.py"

DOCKERFILE_TEXT = DOCKERFILE.read_text(encoding="utf-8")
PROBE_TEXT = PROBE.read_text(encoding="utf-8")
EXPORT_TEXT = EXPORT.read_text(encoding="utf-8")
EVALUATOR_TEXT = EVALUATOR.read_text(encoding="utf-8")


def _dockerfile_arg(name: str) -> str:
    match = re.search(rf"^ARG {name}=(?P<value>\S+)", DOCKERFILE_TEXT, re.MULTILINE)
    assert match, f"ARG {name} a disparu de deploy/Dockerfile.llm"
    return match.group("value")


def _probe_fallback(name: str) -> str:
    """Le repli codé dans le probe pour l'ARG `name` du Dockerfile."""
    match = re.search(
        rf"_arg_from_dockerfile\s+{name}\s+(?P<value>[^\s)}}]+)",
        PROBE_TEXT,
    )
    assert match, (
        f"le probe ne dérive plus {name} de Dockerfile.llm : la valeur est "
        f"redevenue un doublon manuel."
    )
    return match.group("value").strip("\"'")


def test_probe_derives_its_values_from_the_dockerfile():
    """Une valeur recopiée à la main diverge au premier changement, et le probe
    validerait alors une version que l'image ne sert pas."""
    assert "Dockerfile.llm" in PROBE_TEXT
    assert "_arg_from_dockerfile" in PROBE_TEXT


def test_probe_version_fallback_matches_the_dockerfile():
    assert _probe_fallback("OLLAMA_VERSION") == _dockerfile_arg("OLLAMA_VERSION")


def test_probe_base_tag_fallback_matches_the_dockerfile():
    assert _probe_fallback("OLLAMA_MODEL") == _dockerfile_arg("OLLAMA_MODEL")


def test_evaluator_stock_tag_matches_the_dockerfile():
    """`qwen3.8:27b` était écrit en dur dans le probe ET dans l'évaluateur. La
    barrière doit comparer le fine-tune au témoin que l'image sert vraiment."""
    match = re.search(
        r'_dockerfile_arg\(\s*"OLLAMA_MODEL",\s*"(?P<value>[^"]+)"',
        EVALUATOR_TEXT,
    )
    assert match, "l'évaluateur ne dérive plus le tag stock de Dockerfile.llm"
    assert match.group("value") == _dockerfile_arg("OLLAMA_MODEL")


def test_probe_asserts_the_version_it_actually_installed():
    """Imprimer `ollama --version` ne vérifie rien : le verdict porterait sur
    une version que personne n'a lue."""
    assert re.search(r"ollama --version", PROBE_TEXT)
    assert '"$OLLAMA_VERSION"' in PROBE_TEXT
    assert re.search(
        r'INSTALLED_VERSION.*!=?.*OLLAMA_VERSION|\[\s*"\$INSTALLED_VERSION"\s*=\s*"\$OLLAMA_VERSION"\s*\]',
        PROBE_TEXT,
    ), "la version installée n'est comparée à rien"


def test_probe_fails_explicitly_when_ollama_never_answers():
    """La boucle d'attente sortait silencieusement au bout de 60 s ; l'absence
    se manifestait une commande plus loin, avec un message sans rapport."""
    assert "OLLAMA_READY" in PROBE_TEXT
    assert re.search(r'\[\s*"\$OLLAMA_READY"\s*=\s*1\s*\]', PROBE_TEXT)


def test_probe_modelfile_repeats_the_chatml_frame_of_the_image():
    """Un Modelfile dérivé n'hérite ni de `TEMPLATE` ni des `PARAMETER stop`.
    Le probe doit écrire EXACTEMENT ce que la Task 5 bakera, sinon son troisième
    critère (« produit du texte cohérent ») mesure une absence de cadre ChatML
    plutôt que la qualité de l'adaptateur."""
    end = PROBE_TEXT.index('"$WORK/Modelfile"')
    recipe = PROBE_TEXT[PROBE_TEXT.rindex("FROM", 0, end) : end]
    assert "ADAPTER" in recipe
    assert "PARAMETER num_ctx 4096" in recipe
    assert 'PARAMETER stop "<|im_start|>"' in recipe
    assert 'PARAMETER stop "<|im_end|>"' in recipe
    assert "TEMPLATE" in recipe
    assert "{{ .System }}" in recipe
    assert "{{ .Prompt }}" in recipe
    assert "{{ .Response }}" in recipe


def test_probe_runs_the_training_script_with_its_declared_dependencies():
    """Le bloc PEP 723 du script d'entraînement n'est honoré que par `uv run`.
    Lancé par `python` nu sur une machine louée fraîche, il meurt en
    `ModuleNotFoundError: torch` — après le pull de 18 Go."""
    match = re.search(
        r"^\s*[A-Z_=0-9 ]*\buv run\b.*train_otaku_qwen38", PROBE_TEXT, re.MULTILINE
    )
    assert match, "le probe lance l'entraînement sans installer ses dépendances"
    assert not re.search(
        r"^\s*[A-Z_=0-9 ]*python\s+\"?\$\(dirname.*train_otaku_qwen38",
        PROBE_TEXT,
        re.MULTILINE,
    )


def test_the_cheap_unknown_runs_before_the_expensive_training():
    """`convert_lora_to_gguf.py` doit connaître `Qwen3_5ForConditionalGeneration`
    et `git clone --depth 1` prend le master du jour : c'est LE risque neuf. Le
    clone et le téléchargement config-only coûtent deux minutes ; l'entraînement
    de fumée coûte ~54 Go et une heure de GPU. Un échec cher devient gratuit."""
    clone = PROBE_TEXT.index("git clone")
    download = PROBE_TEXT.index("hf download")
    training = PROBE_TEXT.index("train_otaku_qwen38")
    assert clone < training, "llama.cpp est cloné après l'entraînement payé"
    assert download < training, "la config HF est tirée après l'entraînement payé"


def test_both_scripts_clone_llama_cpp_to_the_same_place():
    """Deux conventions (`/tmp/llama.cpp` contre `$WORK/llama.cpp`) pour le même
    outil, dans deux scripts qui tournent sur la même machine."""
    for text, name in ((PROBE_TEXT, "probe"), (EXPORT_TEXT, "export")):
        assert "/tmp/llama.cpp" not in text, f"{name} garde l'ancienne convention"
        assert '"$WORK/llama.cpp"' in text or "$WORK/llama.cpp" in text


def test_the_download_recipe_is_documented_once():
    """Le même pavé de douze lignes était dupliqué mot pour mot dans les deux
    scripts. Une explication dupliquée est une explication qui divergera."""
    marker = "ne charge jamais les poids"
    assert EXPORT_TEXT.count(marker) == 1, "la référence canonique a disparu"
    assert PROBE_TEXT.count(marker) == 0, "le pavé est de nouveau dupliqué"
    assert "export_otaku_adapter.sh" in PROBE_TEXT, "le renvoi croisé manque"
