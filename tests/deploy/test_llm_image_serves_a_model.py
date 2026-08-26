"""L'image LLM doit réellement faire tourner un serveur de modèles.

`brain_service` construit son engine en client OpenAI-compatible contre
LLM_API_BASE. Sur CETTE image -- la seule à poser `SERVES_TEXT=1` -- `/health`
rend le verdict de cet engine (`brain_engine.health_check()`, liste de tags
comprise) ; sur l'image brain, qui ne pose pas le drapeau, il rend une charge
utile de rôle vision et ne sonde rien. Une image sans serveur sur ce port =
GPU inerte, /health "degraded" ou "offline", et le routeur web qui écarte le
service entier.

Ces assertions portent sur le CONTRAT entre le code et l'image -- le port que
le client compose, et le serveur que l'image démarre. Aucun test unitaire ne
l'atteint.
"""

import re
from pathlib import Path

import yaml
from core.utils.local_models import GUARDRAIL_OLLAMA_MODEL, LLM_OLLAMA_MODEL

REPO_ROOT = Path(__file__).resolve().parents[2]
DOCKERFILE = (REPO_ROOT / "deploy" / "Dockerfile.llm").read_text(encoding="utf-8")
CLOUDBUILD = yaml.safe_load(
    (REPO_ROOT / "cloudbuild.yaml").read_text(encoding="utf-8-sig")
)


def test_image_installs_a_model_server():
    assert "ollama.com/install.sh" in DOCKERFILE


def test_the_models_the_code_asks_for_are_actually_in_the_image():
    baked = {
        m.group(1)
        for m in re.finditer(r"ARG (?:OLLAMA_MODEL|GUARDRAIL_MODEL)=(\S+)", DOCKERFILE)
    }
    assert baked, "les modèles doivent être bakés, pas pullés au cold start"
    assert (
        LLM_OLLAMA_MODEL in baked
    ), f"le code demande {LLM_OLLAMA_MODEL!r} mais l'image ne registre que {sorted(baked)}"
    assert GUARDRAIL_OLLAMA_MODEL in baked, (
        f"le guardrail demande {GUARDRAIL_OLLAMA_MODEL!r} mais l'image ne registre "
        f"que {sorted(baked)} -- son 400 ne se verrait que comme un repli silencieux"
    )


def test_ollama_is_recent_enough_to_load_the_qwen3_5_architecture():
    """Inverse du garde du brain, et c'est délibéré.

    L'ancien pin (<= 0.5) protégeait du driver 535, que Cloud Run ne sert plus :
    la plateforme est passée à 580.x (CUDA 13.0), vérifié en prod le 2026-08-25.
    Ce qui compte désormais est un PLANCHER : 0.5.13 est antérieur à
    l'architecture `qwen3_5` et ne sait pas charger qwen3.8 du tout.
    """
    pin = re.search(r"ARG OLLAMA_VERSION=(\S+)", DOCKERFILE)
    assert (
        pin
    ), "Ollama doit rester épinglé : une version flottante rend le build irreproductible"
    major, minor = (int(p) for p in pin.group(1).split(".")[:2])
    assert (major, minor) >= (0, 6), (
        f"Ollama {pin.group(1)} est antérieur à l'architecture qwen3_5 et ne peut "
        "pas charger qwen3.8:27b"
    )


def test_context_window_is_capped_to_fit_the_card():
    """Le KV de qwen3.8 coûte 256 KiB/token (64 couches x 4 têtes KV x head_dim 256
    x 2 x 2 octets). À 4096 il pèse 1.0 GiB ; à 32768 il pèserait 8 GiB et ferait
    déborder les 22.0 GiB de la L4. Ce n'est pas un réglage de confort."""
    assert "PARAMETER num_ctx 4096" in DOCKERFILE


def test_model_server_is_started_and_awaited_before_the_api():
    cmd = DOCKERFILE[DOCKERFILE.index("CMD [") :]
    assert "ollama serve" in cmd
    assert "/api/tags" in cmd
    assert cmd.index("ollama serve") < cmd.index("uvicorn")


def test_ollama_host_matches_the_port_the_engine_dials():
    assert "OLLAMA_HOST=127.0.0.1:11434" in DOCKERFILE


def test_models_are_baked_before_the_source_copy():
    """La couche de modèles est chère ; un changement de code ne doit pas l'invalider."""
    assert DOCKERFILE.index("ollama pull") < DOCKERFILE.index("COPY . .")


def test_cloudbuild_can_actually_build_the_image():
    assert int(CLOUDBUILD["timeout"].rstrip("s")) >= 1800
    assert int(CLOUDBUILD["options"]["diskSizeGb"]) >= 150


def test_cloudbuild_has_a_dedicated_llm_target():
    """Sans étape dédiée, `_BUILD_TARGET=llm` ne construit rien et le déploiement
    pousse silencieusement une image absente ou périmée."""
    step_ids = {s.get("id") for s in CLOUDBUILD["steps"]}
    assert "build-llm" in step_ids
    step = next(s for s in CLOUDBUILD["steps"] if s.get("id") == "build-llm")
    body = "\n".join(step["args"])
    assert "deploy/Dockerfile.llm" in body
    assert 'BUILD_TARGET}" = "llm"' in body
    assert 'BUILD_TARGET}" = "all"' not in body, (
        "l'image LLM pèse ~19 GB : la construire dans le target `all` ferait "
        "exploser tout build générique"
    )


# --- le Modelfile doit dire au modèle QUAND s'arrêter -----------------------
#
# Spec §1 : « Modelfile : PARAMETER num_ctx 4096, plus les PARAMETER stop et le
# TEMPLATE ChatML. Un FROM nu laisse le modèle générer jusqu'au bout de sa
# fenêtre et mourir sur le timeout client à zéro token rendu. »
#
# Ce n'est pas théorique : ce dépôt l'a déjà payé sur le brain (cf. la note
# « Modelfile needs TEMPLATE+stop or it never stops »).


def _modelfile_recipe() -> str:
    """La portion du RUN qui écrit puis vérifie le Modelfile."""
    start = DOCKERFILE.index("ollama pull")
    return DOCKERFILE[start : DOCKERFILE.index("COPY . .")]


def test_modelfile_declares_a_chatml_template():
    recipe = _modelfile_recipe()
    assert "TEMPLATE" in recipe, (
        "un FROM nu laisse le modèle générer jusqu'au bout de num_ctx : le "
        "client abandonne à 90 s avec zéro token rendu"
    )
    for marker in ("<|im_start|>", "<|im_end|>"):
        assert marker in recipe, f"template ChatML incomplet : {marker} manquant"


def test_modelfile_declares_stop_tokens():
    assert "PARAMETER stop" in _modelfile_recipe(), (
        "sans jeton d'arrêt, la génération ne se termine que par épuisement de "
        "la fenêtre de contexte"
    )


def test_the_build_verifies_what_it_wrote():
    """Le `grep` de vérification ne lisait que num_ctx : un TEMPLATE avalé par
    une erreur de quoting serait passé inaperçu et n'aurait fait surface qu'en
    prod, en timeouts."""
    recipe = _modelfile_recipe()
    verification = recipe[recipe.index("ollama show") :]
    assert "num_ctx 4096" in verification
    assert "TEMPLATE" in verification
    assert "PARAMETER stop" in verification


def test_the_warm_up_log_actually_names_the_model():
    """`echo 'warming up $OLLAMA_MODEL...'` en quotes SIMPLES n'interpole rien :
    le log affichait la chaîne littérale et ne servait à rien pendant un cold
    start de plusieurs dizaines de secondes."""
    cmd = DOCKERFILE[DOCKERFILE.index("CMD [") :]
    assert (
        "'warming up $OLLAMA_MODEL" not in cmd
    ), "quotes simples : $OLLAMA_MODEL n'est pas interpolé"
    assert "warming up" in cmd


def test_env_example_pins_a_tag_the_image_actually_bakes():
    """`.env.example` est copié tel quel en `.env` par qui installe le projet.

    Il est resté sur `qwen2.5:7b-instruct` après le passage à qwen3.8 : chaque
    poste qui l'avait copié servait un tag que plus aucune image ne cuit -- et
    ce pin faisait passer localement DEUX tests qui auraient rougi en CI. Deux
    sources de vérité pour un même tag, encore.
    """
    example = (REPO_ROOT / ".env.example").read_text(encoding="utf-8")
    pinned = re.search(r"^LLM_MODEL_NAME=(\S+)", example, re.MULTILINE)
    if not pinned:  # laissé commenté : le défaut du code s'applique, rien à vérifier
        return
    baked = {
        m.group(1)
        for m in re.finditer(r"ARG (?:OLLAMA_MODEL|GUARDRAIL_MODEL)=(\S+)", DOCKERFILE)
    }
    assert pinned.group(1) in baked, (
        f".env.example épingle {pinned.group(1)!r}, que l'image ne registre pas "
        f"({sorted(baked)}) : chaque génération partirait en 404"
    )
