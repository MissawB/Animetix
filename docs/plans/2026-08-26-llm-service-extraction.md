# Extraction du LLM hors du brain — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Servir `qwen3.8:27b` sur un nouveau service Cloud Run `animetix-llm`, seul sur sa L4 avec le guardrail, et réduire `animetix-brain` à la vision.

**Architecture:** Un service GPU dédié au texte (Qwen3.8 + guardrail 1.5B, `num_ctx` verrouillé à 4096 pour tenir dans 22.0 GiB), appelé en direct par le web via `LLM_API_URL`. Le brain garde CLIP, CCIP et SmolVLM et perd Ollama. Chaque GPU ne se réveille que pour son usage.

**Tech Stack:** Docker multi-stage, Ollama, Cloud Run GPU (NVIDIA L4), Cloud Build, `dependency-injector`, pytest.

**Spec:** [docs/specs/2026-08-26-llm-service-extraction-design.md](../specs/2026-08-26-llm-service-extraction-design.md)

## Global Constraints

- Région : `europe-west1` pour les deux services. Pas de migration de région.
- GPU : `nvidia-l4`, 1 par instance. Pas de changement de type de GPU.
- Le nouveau service : `cpu: 8`, `memory: 32Gi`, `min_instances: 0`, `max_instances: 3`, `port: 7861`.
- `num_ctx` de `qwen3.8:27b` = **4096**, verrouillé dans le Modelfile. Le KV coûte 256 KiB/token ; 8192 coûterait 1 GiB de plus, 32768 dépasserait la carte.
- Budget VRAM cible : ~20.0 GiB sur 22.0. Marge ~2 GiB, aucune addition sans refaire le calcul.
- Les modèles sont **bakés** dans l'image, jamais pullés au démarrage : le service descend à zéro et un téléchargement à froid dépasserait la deadline de requête.
- **Aucun `LLM_MODEL_NAME` dans `deployments.yaml`.** Le tag servi a une source de vérité unique : `LLM_OLLAMA_MODEL` dans `backend/core/utils/local_models.py`.
- Les secrets sont montés en `secretKeyRef`, jamais en clair dans une image.
- La CI ne construit que le web. Toute image GPU se déploie **à la main**.
- Ordre non négociable : le brain n'est réduit qu'en **dernier**, une fois `animetix-llm` vérifié en prod.

---

### Task 1: Probe — valider un Ollama récent sur le driver 580

Le pin `0.5.13` est antérieur à l'architecture `qwen3_5` et ne sait pas la charger. Le dépinnage est le seul changement du plan dont l'échec est **silencieux** : un Ollama qui refuse le GPU retombe sur CPU sans erreur, seulement de la lenteur. On le mesure sur une image de ~10 Mo avant de construire les ~19 Go.

**Files:**
- Create: `deploy/probe/Dockerfile.ollama-probe` (jetable, non commité en l'état — voir Step 5)

**Interfaces:**
- Consumes: rien.
- Produces: `OLLAMA_VERSION_VALIDATED` — la chaîne de version exacte (ex. `0.12.3`) qui a démarré en CUDA sur la L4 **et** chargé `qwen3.8:27b`. Les Tasks 3 et 9 la consomment.

- [ ] **Step 1: Écrire le probe**

```dockerfile
# deploy/probe/Dockerfile.ollama-probe
# JETABLE. Objectif unique : répondre à "quel Ollama démarre en CUDA sur le
# driver Cloud Run, et charge-t-il qwen3.8:27b ?" -- sans payer un build de 19 GB.
FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
    curl ca-certificates zstd \
    && rm -rf /var/lib/apt/lists/*

# Passer une version explicite au build : `docker build --build-arg OLLAMA_VERSION=...`
ARG OLLAMA_VERSION
RUN curl -fsSL https://ollama.com/install.sh | OLLAMA_VERSION=${OLLAMA_VERSION} sh

ENV OLLAMA_HOST=127.0.0.1:11434

# Le probe pull au runtime (contrairement à l'image réelle qui bake) : on teste
# la compatibilité, pas le cold start. Il sort en échec si le GPU n'est pas pris.
CMD ["sh", "-c", "\
  ollama serve & \
  for _ in $(seq 1 60); do curl -fs http://127.0.0.1:11434/api/tags >/dev/null 2>&1 && break; sleep 1; done; \
  ollama --version; \
  ollama pull qwen3.8:27b; \
  ollama run qwen3.8:27b 'dis bonjour' --verbose; \
  sleep 5"]
```

- [ ] **Step 2: Construire et lancer le probe comme job Cloud Run GPU**

Le contexte de build est `deploy/probe/` seul — pas la racine du dépôt : le
probe n'a besoin d'aucune source, et lui envoyer le dépôt entier coûterait des
minutes d'upload pour rien.

```bash
docker build --build-arg OLLAMA_VERSION=0.12.3 \
  -t europe-west9-docker.pkg.dev/animetix/animetix-repo/ollama-probe:latest \
  -f deploy/probe/Dockerfile.ollama-probe deploy/probe/

gcloud builds submit \
  --tag=europe-west9-docker.pkg.dev/animetix/animetix-repo/ollama-probe:latest \
  --project=animetix \
  deploy/probe/

gcloud beta run jobs create ollama-probe \
  --image=europe-west9-docker.pkg.dev/animetix/animetix-repo/ollama-probe:latest \
  --region=europe-west1 --gpu=1 --gpu-type=nvidia-l4 \
  --cpu=8 --memory=32Gi --max-retries=0 --task-timeout=900s \
  --project=animetix

gcloud run jobs execute ollama-probe --region=europe-west1 --wait --project=animetix
```

- [ ] **Step 3: Lire le verdict dans les logs**

```bash
gcloud logging read \
  'resource.type="cloud_run_job" AND resource.labels.job_name="ollama-probe"' \
  --limit=50 --format="value(textPayload)" --freshness=1h --project=animetix
```

Attendu — les trois lignes qui valident, toutes obligatoires :

1. `msg="inference compute" library=cuda ... name="NVIDIA L4" total="22.0 GiB"`
   → le GPU est pris. Si `library=cpu`, cette version est **rejetée**.
2. Aucun `WARN` de type `cuda_compat.go "NVIDIA driver too old"`.
3. `ollama run` retourne du texte, et `--verbose` rapporte un `eval rate` supérieur
   à 15 tok/s. En-dessous, c'est un fallback CPU déguisé.

Relever aussi `load_tensors: CUDA0 model buffer size` — c'est la mesure réelle
des poids en VRAM, à comparer aux 16.8 GiB estimés dans la spec.

- [ ] **Step 4: Si la version échoue, itérer**

Rebuild avec `--build-arg OLLAMA_VERSION=<autre>` et relancer. ~4 min par
itération. Ne pas passer à la Task 3 sans une version qui satisfait les trois
critères ci-dessus.

- [ ] **Step 5: Consigner le résultat et nettoyer**

Noter la version validée et le `CUDA0 model buffer size` mesuré dans la section
« Séquence de validation » de la spec, puis :

```bash
gcloud run jobs delete ollama-probe --region=europe-west1 --quiet --project=animetix
git add deploy/probe/Dockerfile.ollama-probe docs/specs/2026-08-26-llm-service-extraction-design.md
git commit -m "chore(llm): probe la compatibilite Ollama/driver 580 avant de baker 19 GB"
```

Le probe est commité : il coûte 10 Mo et resservira au prochain dépinnage.

---

### Task 2: Pointer le rôle LLM sur Qwen3.8

**Files:**
- Modify: `backend/core/utils/local_models.py:26`
- Test: `tests/deploy/test_llm_model_tag_is_baked.py` (créé en Task 3, qui contient le Dockerfile qu'il lit)

**Interfaces:**
- Consumes: rien.
- Produces: `LLM_OLLAMA_MODEL == "qwen3.8:27b"` et `GUARDRAIL_OLLAMA_MODEL == "qwen2.5:1.5b-instruct"` (inchangé). Les Tasks 3, 7 et 9 en dépendent.

> **Ordre :** cette task casse volontairement `tests/deploy/test_brain_model_tag_is_baked.py`,
> qui asserte que le défaut est baké dans `Dockerfile.brain`. C'est attendu : la
> Task 3 crée le Dockerfile qui le rebake, et la Task 9 retire le garde côté brain.
> Exécuter les Tasks 2 et 3 **dans la même session**, sans commit intermédiaire vert.

- [ ] **Step 1: Modifier le défaut du rôle**

Remplacer la ligne 26 et actualiser le commentaire qui la précède :

```python
# Must name a tag the LLM image actually registers with Ollama: Ollama 404s on
# an unknown tag, and downstream that reads as "the whole service is offline" --
# which is exactly how prod broke (`qwen3.5` asked for, `qwen3.5:9b` baked).
#
# Depuis l'extraction du LLM (2026-08-26), ce tag est baké par
# `deploy/Dockerfile.llm` et servi par `animetix-llm`, PAS par le brain : le
# brain n'embarque plus Ollama. Garde : tests/deploy/test_llm_model_tag_is_baked.py.
LLM_OLLAMA_MODEL = os.getenv("LLM_MODEL_NAME", "qwen3.8:27b")
```

- [ ] **Step 2: Vérifier qu'aucun autre défaut ne pointe encore vers l'ancien 7B**

Run: `grep -rn "qwen2.5:7b-instruct" backend/ --include="*.py"`
Expected: aucune ligne hors commentaires historiques. Le rôle guardrail garde `qwen2.5:1.5b-instruct`, c'est correct et voulu.

- [ ] **Step 3: Ne pas commiter ici**

L'arbre est volontairement rouge jusqu'à la Task 3. Enchaîner.

---

### Task 3: L'image `deploy/Dockerfile.llm`

**Files:**
- Create: `deploy/Dockerfile.llm`
- Create: `tests/deploy/test_llm_image_serves_a_model.py`
- Create: `tests/deploy/test_llm_model_tag_is_baked.py`

**Interfaces:**
- Consumes: `OLLAMA_VERSION_VALIDATED` (Task 1) ; `LLM_OLLAMA_MODEL`, `GUARDRAIL_OLLAMA_MODEL` (Task 2).
- Produces: une image qui registre les tags `qwen3.8:27b` et `qwen2.5:1.5b-instruct`, écoute sur `127.0.0.1:11434`, et sert `brain_service:app` sur le port 7861.

- [ ] **Step 1: Écrire les tests qui échouent**

```python
# tests/deploy/test_llm_image_serves_a_model.py
"""L'image LLM doit réellement faire tourner un serveur de modèles.

`brain_service` construit son engine en client OpenAI-compatible contre
LLM_API_BASE et expose /health comme la santé de cet engine. Une image sans
serveur sur ce port = GPU inerte, /health "offline", et le routeur web qui
écarte le service entier.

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
    assert LLM_OLLAMA_MODEL in baked, (
        f"le code demande {LLM_OLLAMA_MODEL!r} mais l'image ne registre que {sorted(baked)}"
    )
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
    assert pin, "Ollama doit rester épinglé : une version flottante rend le build irreproductible"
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
```

```python
# tests/deploy/test_llm_model_tag_is_baked.py
"""Le service ne peut servir qu'un tag que sa propre image a registré.

Ollama 404 sur un tag inconnu, et ce 404 est invisible : `health_check` sonde
`/api/tags` pour la JOIGNABILITÉ et ne vérifie jamais que `model_name` figure
dans la liste. La prod a tourné comme ça -- révision pinnée sur `qwen3.5:9b`,
image bakant `otaku-qwen:7b`.

Ce fichier lit les DÉFAUTS COMMITÉS via regex, sans importer : un
`LLM_MODEL_NAME` posé par un développeur ne doit pas décider si le garde passe.
Complémentaire de test_llm_image_serves_a_model.py, qui teste la valeur
EFFECTIVE en important la constante. Ne pas fusionner : modes de panne différents.
"""

import pathlib
import re

import yaml

ROOT = pathlib.Path(__file__).resolve().parents[2]
DOCKERFILE = ROOT / "deploy" / "Dockerfile.llm"
DEPLOYMENTS = ROOT / "deploy" / "deployments.yaml"
LOCAL_MODELS = ROOT / "backend" / "core" / "utils" / "local_models.py"

BAKED_ARGS = ("OLLAMA_MODEL", "GUARDRAIL_MODEL")


def _baked_tags() -> set[str]:
    text = DOCKERFILE.read_text(encoding="utf-8")
    tags = set()
    for arg in BAKED_ARGS:
        match = re.search(rf"^ARG {arg}=(?P<tag>\S+)", text, re.MULTILINE)
        assert match, f"ARG {arg} a disparu de Dockerfile.llm"
        tags.add(match.group("tag"))
    return tags


def test_llm_manifest_does_not_pin_an_unbaked_tag():
    llm_env = yaml.safe_load(DEPLOYMENTS.read_text(encoding="utf-8"))["gcp_services"][
        "llm"
    ]["env_vars"]
    pinned = llm_env.get("LLM_MODEL_NAME")
    if pinned is None:
        return  # Pas d'override : la constante de rôle décide, couvert ci-dessous.
    assert pinned in _baked_tags(), (
        f"deployments.yaml pinne LLM_MODEL_NAME={pinned!r}, que Dockerfile.llm ne "
        f"registre jamais (bakés : {sorted(_baked_tags())})."
    )


def test_local_models_default_tag_is_baked():
    match = re.search(
        r'LLM_OLLAMA_MODEL = os\.getenv\(\s*"LLM_MODEL_NAME",\s*"(?P<tag>[^"]+)"',
        LOCAL_MODELS.read_text(encoding="utf-8"),
    )
    assert match, "le défaut de LLM_OLLAMA_MODEL ne correspond plus à la forme attendue"
    assert match.group("tag") in _baked_tags()


def test_guardrail_role_default_tag_is_baked():
    match = re.search(
        r'GUARDRAIL_OLLAMA_MODEL = os\.getenv\(\s*"GUARDRAIL_MODEL_NAME",\s*"(?P<tag>[^"]+)"',
        LOCAL_MODELS.read_text(encoding="utf-8"),
    )
    assert match, "GUARDRAIL_OLLAMA_MODEL n'est plus déclaré dans local_models.py"
    assert match.group("tag") in _baked_tags()
```

- [ ] **Step 2: Lancer les tests pour vérifier qu'ils échouent**

Run: `.venv/Scripts/python -m pytest tests/deploy/test_llm_image_serves_a_model.py tests/deploy/test_llm_model_tag_is_baked.py -v`
Expected: FAIL — `FileNotFoundError: deploy/Dockerfile.llm`

- [ ] **Step 3: Écrire le Dockerfile**

Remplacer `<OLLAMA_VERSION_VALIDATED>` par la version relevée en Task 1.

```dockerfile
# ---------------------------------------------------------------------------
# animetix-llm — le service de génération de texte.
#
# Extrait du brain le 2026-08-26 : qwen3.8:27b pèse 18 GB et la L4 du brain
# n'avait que ~11.8 GiB disponibles au pic (trois modèles Ollama résidents plus
# CLIP, CCIP et SmolVLM). Ici Qwen3.8 est seul sur sa carte avec le guardrail.
#
# Pas d'étage de bake GGUF : ils n'existaient que pour le fine-tune otaku,
# abandonné. On économise ~90 min de build.
# ---------------------------------------------------------------------------
FROM python:3.12-slim AS llm-builder
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential gcc libpq-dev libsndfile1 ffmpeg zstd \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

COPY requirements-brain.txt .
RUN pip install --no-cache-dir -r requirements-brain.txt

# ---------------------------------------------------------------------------
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:$PATH" \
    PYTHONPATH="/app/backend:${PYTHONPATH}" \
    OLLAMA_HOST=127.0.0.1:11434 \
    OLLAMA_MODELS=/opt/ollama/models \
    OLLAMA_KEEP_ALIVE=24h

WORKDIR /app

COPY --from=llm-builder /opt/venv /opt/venv

RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq5 libsndfile1 ffmpeg curl ca-certificates zstd \
    && rm -rf /var/lib/apt/lists/*

# Ollama n'est plus épinglé BAS mais épinglé HAUT, et l'inversion est le point
# du fichier. L'ancien pin 0.5.13 protégeait du driver Cloud Run 535 ; la
# plateforme sert désormais 580.x (CUDA 13.0), vérifié en prod le 2026-08-25 par
# `msg="inference compute" library=cuda ... driver=13.0 name="NVIDIA L4"`.
# 0.5.13 est antérieur à l'architecture `qwen3_5` et ne charge pas qwen3.8.
# La version ci-dessous est celle validée par le probe GPU (cf. plan Task 1) :
# elle démarre en `library=cuda` sur cette plateforme exacte.
ARG OLLAMA_VERSION=<OLLAMA_VERSION_VALIDATED>
RUN curl -fsSL https://ollama.com/install.sh | OLLAMA_VERSION=${OLLAMA_VERSION} sh

ARG OLLAMA_MODEL=qwen3.8:27b
ENV OLLAMA_MODEL=${OLLAMA_MODEL}

# Modérateur du guardrail. Il DÉMÉNAGE avec le LLM : le laisser sur le brain
# ferait réveiller deux L4 à chaque message de chat (modération puis génération).
ARG GUARDRAIL_MODEL=qwen2.5:1.5b-instruct
ENV GUARDRAIL_MODEL=${GUARDRAIL_MODEL}

# num_ctx 4096 est un GARDE, pas un réglage. Le KV de qwen3.8 coûte 256 KiB par
# token (64 couches x 4 têtes KV x head_dim 256 x 2 x 2 octets) : 1.0 GiB à 4096,
# 8 GiB à 32768. Budget de la carte : 16.8 (poids) + 1.0 (KV) + 1.5 (guardrail)
# + 0.7 (buffers) = ~20.0 GiB sur 22.0. Monter num_ctx fait déborder.
RUN ollama serve & \
    OLLAMA_PID=$!; \
    for _ in $(seq 1 30); do ollama list >/dev/null 2>&1 && break; sleep 1; done; \
    ollama pull "$OLLAMA_MODEL" \
    && ollama pull "$GUARDRAIL_MODEL" \
    && printf 'FROM %s\nPARAMETER num_ctx 4096\n' "$OLLAMA_MODEL" > /tmp/Modelfile.capped \
    && ollama create "$OLLAMA_MODEL" -f /tmp/Modelfile.capped \
    && ollama show "$OLLAMA_MODEL" --modelfile | grep -q 'num_ctx 4096' \
    && ollama list \
    && kill "$OLLAMA_PID"

COPY . .

# Drop root, parité avec les autres images. Les blobs sous /opt/ollama restent
# root-owned : servir ne fait que LIRE, et un chown récursif dupliquerait ~19 GB
# dans une nouvelle couche. HOME doit être writable : `ollama serve` y écrit sa
# paire de clés au démarrage.
RUN useradd --create-home --uid 1000 appuser
ENV HOME=/home/appuser
USER appuser

EXPOSE 7861

HEALTHCHECK --interval=30s --timeout=10s --start-period=180s --retries=3 \
    CMD curl -fs http://127.0.0.1:7861/health || exit 1

# Ollama d'abord, puis l'API -- et on attend que le serveur de modèles réponde
# avant qu'uvicorn prenne du trafic, sinon /health dit "offline" pendant les
# premières secondes du cold start et le routeur écarte le service pour tout le
# TTL. Le warm-up est ce qui rend la première vraie requête survivable : charger
# ~17 GiB en VRAM prend des dizaines de secondes et le client abandonne à 90 s.
CMD ["sh", "-c", "ollama serve & for _ in $(seq 1 60); do curl -fs http://127.0.0.1:11434/api/tags >/dev/null 2>&1 && break; sleep 1; done; echo 'warming up $OLLAMA_MODEL...'; curl -s -X POST http://127.0.0.1:11434/api/generate -d \"{\\\"model\\\":\\\"$OLLAMA_MODEL\\\",\\\"prompt\\\":\\\"hi\\\",\\\"stream\\\":false,\\\"options\\\":{\\\"num_predict\\\":1}}\" >/dev/null; echo 'warming up $GUARDRAIL_MODEL...'; curl -s -X POST http://127.0.0.1:11434/api/generate -d \"{\\\"model\\\":\\\"$GUARDRAIL_MODEL\\\",\\\"prompt\\\":\\\"hi\\\",\\\"stream\\\":false,\\\"options\\\":{\\\"num_predict\\\":1}}\" >/dev/null; echo 'models resident'; exec uvicorn adapters.inference.brain_service:app --host 0.0.0.0 --port ${PORT:-7861}"]
```

- [ ] **Step 4: Lancer les tests**

Run: `.venv/Scripts/python -m pytest tests/deploy/test_llm_image_serves_a_model.py -v`
Expected: PASS, sauf `test_llm_manifest_does_not_pin_an_unbaked_tag` qui échoue en `KeyError: 'llm'` — l'entrée manifeste arrive en Task 5.

- [ ] **Step 5: Commit**

```bash
git add deploy/Dockerfile.llm tests/deploy/test_llm_image_serves_a_model.py \
        tests/deploy/test_llm_model_tag_is_baked.py backend/core/utils/local_models.py
git commit -m "feat(llm): baker qwen3.8 dans son image, num_ctx verrouille a 4096"
```

---

### Task 4: Cible de build `llm` dans Cloud Build

**Files:**
- Modify: `cloudbuild.yaml` (substitution `_BUILD_TARGET`, nouvelle étape)
- Test: `tests/deploy/test_llm_image_serves_a_model.py` (déjà écrit, `test_cloudbuild_can_actually_build_the_image`)

**Interfaces:**
- Consumes: `deploy/Dockerfile.llm` (Task 3).
- Produces: `_BUILD_TARGET=llm` construit et pousse `animetix-repo/llm:${_TAG}`.

- [ ] **Step 1: Écrire le test qui échoue**

Ajouter à `tests/deploy/test_llm_image_serves_a_model.py` :

```python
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
```

- [ ] **Step 2: Lancer le test pour vérifier qu'il échoue**

Run: `.venv/Scripts/python -m pytest tests/deploy/test_llm_image_serves_a_model.py::test_cloudbuild_has_a_dedicated_llm_target -v`
Expected: FAIL — `StopIteration` / `build-llm` absent.

- [ ] **Step 3: Ajouter l'étape dans `cloudbuild.yaml`**

Après l'étape `build-brain`, et actualiser le commentaire de `_BUILD_TARGET` en tête de fichier (`'web', 'brain', 'llm', 'dataflow', ou 'all'`) :

```yaml
  # --- LLM Image Build & Push ---
  # Volontairement HORS du target `all` : l'image pèse ~19 GB (poids de
  # qwen3.8:27b bakés) et un build générique n'a aucune raison de la payer.
  # Elle ne se construit que sur demande explicite, comme elle ne se déploie
  # qu'à la main.
  - name: 'gcr.io/cloud-builders/docker'
    id: 'build-llm'
    entrypoint: 'bash'
    args:
      - '-c'
      - |
        if [ "${_BUILD_TARGET}" = "llm" ]; then
          docker pull europe-west9-docker.pkg.dev/animetix/animetix-repo/llm:latest || true
          docker build --pull \
            --cache-from europe-west9-docker.pkg.dev/animetix/animetix-repo/llm:latest \
            -t europe-west9-docker.pkg.dev/animetix/animetix-repo/llm:latest \
            -t europe-west9-docker.pkg.dev/animetix/animetix-repo/llm:${_TAG} \
            -f deploy/Dockerfile.llm .
          docker push europe-west9-docker.pkg.dev/animetix/animetix-repo/llm:latest
          docker push europe-west9-docker.pkg.dev/animetix/animetix-repo/llm:${_TAG}
        else
          echo "Skipping llm build"
        fi
```

- [ ] **Step 4: Lancer les tests**

Run: `.venv/Scripts/python -m pytest tests/deploy/test_llm_image_serves_a_model.py -v`
Expected: PASS sauf `test_llm_manifest_does_not_pin_an_unbaked_tag` (Task 5).

- [ ] **Step 5: Commit**

```bash
git add cloudbuild.yaml tests/deploy/test_llm_image_serves_a_model.py
git commit -m "build(llm): cible de build dediee, hors du target all (19 GB)"
```

---

### Task 5: Entrée `llm` dans `deployments.yaml`

**Files:**
- Modify: `deploy/deployments.yaml`
- Create: `tests/deploy/test_deploy_llm_config.py`

**Interfaces:**
- Consumes: rien.
- Produces: `config["gcp_services"]["llm"]` avec `name`, `region`, `image_base`, `service_account`, `vpc_network`, `vpc_subnet`, `gpu`, `gpu_type`, `cpu`, `memory`, `min_instances`, `max_instances`, `port`, `secrets`, `env_vars`. La Task 6 le lit.

- [ ] **Step 1: Écrire le test qui échoue**

```python
# tests/deploy/test_deploy_llm_config.py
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
```

- [ ] **Step 2: Lancer le test pour vérifier qu'il échoue**

Run: `.venv/Scripts/python -m pytest tests/deploy/test_deploy_llm_config.py -v`
Expected: FAIL — `KeyError: 'llm'`

- [ ] **Step 3: Ajouter l'entrée**

Dans `gcp_services`, après le bloc `brain` :

```yaml
  llm:
    name: "animetix-llm"
    region: "europe-west1"
    image_base: "europe-west9-docker.pkg.dev/animetix/animetix-repo/llm"
    service_account: "836616987676-compute@developer.gserviceaccount.com"
    vpc_network: "default"
    vpc_subnet: "default"
    gpu: 1
    gpu_type: "nvidia-l4"
    # 8 CPU / 32 GiB : le plancher L4 est 4/16Gi, mais streamer 18 GB de poids
    # vers la VRAM avec 16 GiB de RAM système est inutilement serré, et la doc
    # Cloud Run recommande ce couple pour une L4.
    cpu: 8
    memory: "32Gi"
    min_instances: 0
    max_instances: 3
    port: 7861
    secrets:
      - "LLM_API_KEY=LLM_API_KEY:latest"
    env_vars:
      DJANGO_ENV: "production"
      LLM_API_BASE: "http://localhost:11434/v1"
      # Pas de LLM_MODEL_NAME ici, délibérément -- même raison que sur le brain.
      # Le tag servi a une source de vérité unique : LLM_OLLAMA_MODEL dans
      # backend/core/utils/local_models.py, que Dockerfile.llm bake. Pinner ici
      # est exactement ce qui a laissé le manifeste dériver de l'image et
      # produit des 404 sur toute génération pendant que /health disait online.
```

- [ ] **Step 4: Créer le secret et lancer les tests**

```bash
python -c "import secrets; print(secrets.token_urlsafe(32))" \
  | gcloud secrets create LLM_API_KEY --data-file=- --project=animetix
```

Run: `.venv/Scripts/python -m pytest tests/deploy/test_deploy_llm_config.py tests/deploy/test_llm_model_tag_is_baked.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add deploy/deployments.yaml tests/deploy/test_deploy_llm_config.py
git commit -m "feat(llm): manifeste du service, L4 west1 sans pin de tag"
```

---

### Task 6: `scripts/deploy/gcp/deploy_llm.py`

**Files:**
- Create: `scripts/deploy/gcp/deploy_llm.py`
- Create: `tests/deploy/test_deploy_llm.py`

**Interfaces:**
- Consumes: `config["gcp_services"]["llm"]` (Task 5), cible de build `llm` (Task 4).
- Produces: `main()` qui construit puis déploie, et imprime l'URL du service — la valeur à poser dans `LLM_API_URL` en Task 7.

- [ ] **Step 1: Écrire le test qui échoue**

```python
# tests/deploy/test_deploy_llm.py
"""Le déploiement du LLM est MANUEL et doit le rester.

La CI ne construit que le web. Un `deploy_llm` branché sur un push donnerait un
workflow vert et une image jamais reconstruite -- le motif exact qui a laissé
une dépendance manquante en prod pendant des semaines.
"""

import pathlib
import re

SCRIPT = (
    pathlib.Path(__file__).resolve().parents[2]
    / "scripts" / "deploy" / "gcp" / "deploy_llm.py"
).read_text(encoding="utf-8")


def test_builds_only_the_llm_target():
    assert "_BUILD_TARGET=llm" in SCRIPT, (
        "sans substitution explicite, `builds submit` retomberait sur le target "
        "`all` et reconstruirait web + brain + dataflow"
    )


def test_passes_the_gpu_flags_from_the_manifest():
    for flag in ("--gpu=", "--gpu-type=", "--cpu=", "--memory="):
        assert flag in SCRIPT
    assert "--no-cpu-throttling" in SCRIPT, (
        "sans ça le CPU est bridé hors requête et le warm-up du modèle traîne"
    )


def test_reads_its_sizing_from_the_manifest_not_from_literals():
    """Un chiffre en dur ici dériverait de deployments.yaml sans que rien ne le
    signale, et le budget VRAM se déciderait à deux endroits."""
    assert "llm_config['gpu']" in SCRIPT or 'llm_config["gpu"]' in SCRIPT
    assert not re.search(r"--gpu-type=nvidia-l4", SCRIPT)


def test_is_not_wired_into_ci():
    workflows = (
        pathlib.Path(__file__).resolve().parents[2] / ".github" / "workflows"
    )
    for wf in workflows.glob("*.yml"):
        assert "deploy_llm" not in wf.read_text(encoding="utf-8"), (
            f"{wf.name} référence deploy_llm : le déploiement GPU reste manuel"
        )
```

- [ ] **Step 2: Lancer le test pour vérifier qu'il échoue**

Run: `.venv/Scripts/python -m pytest tests/deploy/test_deploy_llm.py -v`
Expected: FAIL — `FileNotFoundError: scripts/deploy/gcp/deploy_llm.py`

- [ ] **Step 3: Écrire le script**

Calquer `deploy_brain.py`, dont on reprend `run_command`, `find_project_root`, `load_config` et `get_git_tag` à l'identique (mêmes défauts, même reconfiguration UTF-8 pour les consoles Windows en cp1252). Le `main()` diffère ainsi :

```python
def main():
    config = load_config()
    project_id = config["global"]["project_id"]
    llm_config = config["gcp_services"]["llm"]

    git_tag = get_git_tag()
    image_tag = f"{llm_config['image_base']}:{git_tag}"

    # Step 1 : build. `_BUILD_TARGET=llm` explicitement -- le défaut `all`
    # reconstruirait web + brain + dataflow pour rien.
    print("\n--- Step 1: Building LLM image with Google Cloud Build ---")
    run_command([
        "gcloud", "builds", "submit",
        "--config=cloudbuild.yaml",
        f"--project={project_id}",
        f"--substitutions=_BUILD_TARGET=llm,_TAG={git_tag}",
        ".",
    ])

    # Step 2 : déploiement. Tout le dimensionnement vient du manifeste : le
    # budget VRAM (~20.0 GiB sur 22.0) ne doit pas se décider à deux endroits.
    print("\n--- Step 2: Deploying LLM service with Nvidia L4 GPU ---")
    secrets_str = ",".join(llm_config["secrets"])
    env_vars_str = ",".join(f"{k}={v}" for k, v in llm_config["env_vars"].items())

    run_command([
        "gcloud", "beta", "run", "deploy", llm_config["name"],
        f"--image={image_tag}",
        f"--region={llm_config['region']}",
        f"--service-account={llm_config['service_account']}",
        f"--network={llm_config['vpc_network']}",
        f"--subnet={llm_config['vpc_subnet']}",
        "--vpc-egress=private-ranges-only",
        f"--gpu={llm_config['gpu']}",
        f"--gpu-type={llm_config['gpu_type']}",
        f"--cpu={llm_config['cpu']}",
        f"--memory={llm_config['memory']}",
        "--no-cpu-throttling",
        f"--min-instances={llm_config['min_instances']}",
        f"--max-instances={llm_config['max_instances']}",
        f"--set-secrets={secrets_str}",
        f"--set-env-vars={env_vars_str}",
        f"--port={llm_config['port']}",
        "--allow-unauthenticated",
        f"--project={project_id}",
    ])

    # Step 3 : l'URL, à poser dans LLM_API_URL côté web.
    print("\n--- Step 3: Retrieving LLM service URL ---")
    url = run_command([
        "gcloud", "run", "services", "describe", llm_config["name"],
        f"--region={llm_config['region']}",
        "--format=value(status.url)",
        f"--project={project_id}",
    ]).stdout.strip()
    print(f"\nLLM_API_URL={url}")


if __name__ == "__main__":
    main()
```

- [ ] **Step 4: Lancer les tests**

Run: `.venv/Scripts/python -m pytest tests/deploy/test_deploy_llm.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add scripts/deploy/gcp/deploy_llm.py tests/deploy/test_deploy_llm.py
git commit -m "feat(llm): script de deploiement manuel, dimensionnement lu au manifeste"
```

---

### Task 7: Câbler le web sur `animetix-llm`

**Files:**
- Modify: `backend/core/config.py:21` (ajout de `LLM_API_URL`, `LLM_API_KEY`)
- Modify: `backend/api/animetix/containers/inference.py` — providers `brain_guardrail_adapter` (~l.100) et `brain_api_adapter` (~l.114)
- Test: `tests/adapters/test_llm_service_wiring.py`

**Interfaces:**
- Consumes: `LLM_OLLAMA_MODEL`, `GUARDRAIL_OLLAMA_MODEL` (Task 2) ; l'URL imprimée par la Task 6.
- Produces: les deux providers texte composent `LLM_API_URL` avec `settings.LLM_API_KEY`.

- [ ] **Step 1: Écrire le test qui échoue**

Le piège du dépôt : `service.override(MagicMock())` répond à n'importe quel nom de méthode et laisse passer les bugs de câblage. On asserte donc l'URL **effective** de l'adaptateur construit, pas la présence d'un attribut.

```python
# tests/adapters/test_llm_service_wiring.py
"""Les appelants texte doivent composer animetix-llm, pas le brain.

Depuis l'extraction (2026-08-26) le brain n'embarque plus Ollama : un provider
resté sur BRAIN_API_URL composerait un port sans serveur et chaque génération
échouerait pendant que /health du brain répondrait toujours "online".
"""

import os
from unittest.mock import patch

import pytest


@pytest.fixture
def container():
    from animetix.containers.inference import InferenceContainer

    return InferenceContainer()


def test_text_adapter_dials_the_llm_service_not_the_brain(container):
    with patch.dict(
        os.environ,
        {"LLM_API_URL": "https://animetix-llm.example/", "BRAIN_API_URL": "https://brain.example/"},
    ):
        adapter = container.brain_api_adapter()
    assert "animetix-llm" in adapter.api_url
    assert "brain.example" not in adapter.api_url


def test_guardrail_adapter_moved_with_the_llm(container):
    """Le guardrail déménage AVEC le LLM : le laisser sur le brain réveillerait
    deux L4 par message de chat (modération puis génération)."""
    with patch.dict(
        os.environ,
        {"LLM_API_URL": "https://animetix-llm.example/", "BRAIN_API_URL": "https://brain.example/"},
    ):
        adapter = container.brain_guardrail_adapter()
    assert "animetix-llm" in adapter.api_url


def test_guardrail_is_pinned_to_the_small_model(container):
    """La modération est une classification à sortie courte. La faire tourner sur
    le 27B mettrait deux appels au gros modèle sur le chemin critique du chat."""
    from core.utils.local_models import GUARDRAIL_OLLAMA_MODEL

    with patch.dict(os.environ, {"LLM_API_URL": "https://animetix-llm.example/"}):
        adapter = container.brain_guardrail_adapter()
    assert adapter.model == GUARDRAIL_OLLAMA_MODEL
    assert "1.5b" in adapter.model
```

- [ ] **Step 2: Lancer le test pour vérifier qu'il échoue**

Run: `.venv/Scripts/python -m pytest tests/adapters/test_llm_service_wiring.py -v`
Expected: FAIL — `assert "animetix-llm" in "https://brain.example/"`

- [ ] **Step 3: Déclarer les réglages**

Dans `backend/core/config.py`, à côté de `BRAIN_API_URL` :

```python
    # Service de génération de texte, séparé du brain depuis 2026-08-26.
    # Le brain n'embarque plus Ollama : tout ce qui génère du texte compose ici.
    LLM_API_URL: Optional[str] = None
    LLM_API_KEY: Optional[str] = None
```

- [ ] **Step 4: Repointer les deux providers**

Dans `backend/api/animetix/containers/inference.py`, remplacer dans **les deux** providers `brain_guardrail_adapter` et `brain_api_adapter` :

```python
        api_url=os.getenv("LLM_API_URL", ""),
        api_key=settings.LLM_API_KEY,
```

et actualiser le commentaire du guardrail :

```python
    # Le même adaptateur que celui de la chaîne, épinglé sur le modérateur.
    # Séparé de `brain_api_adapter` pour que la modération n'occupe pas le 27B.
    # Depuis l'extraction du LLM, les deux composent animetix-llm : le guardrail
    # a déménagé avec Qwen3.8 pour que le chemin de chat complet (modération puis
    # génération) tienne sur UNE carte au lieu d'en réveiller deux.
```

- [ ] **Step 5: Lancer les tests**

Run: `.venv/Scripts/python -m pytest tests/adapters/test_llm_service_wiring.py tests/adapters/test_inference_container_wiring.py -v`
Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add backend/core/config.py backend/api/animetix/containers/inference.py \
        tests/adapters/test_llm_service_wiring.py
git commit -m "feat(llm): le web compose animetix-llm, guardrail compris"
```

---

### Task 8: Repointer les six pipelines qui génèrent du texte

Sur les 15 consommateurs de `BRAIN_API_URL`, six génèrent du texte. Les laisser
produirait le motif déjà vu deux fois ici : CI verte, fonctionnalité morte.

**Files:**
- Modify: `backend/pipeline/characters/extract_akinetix_attributes.py:27`
- Modify: `backend/pipeline/characters/refine_characters.py:25`
- Modify: `backend/pipeline/data_intelligence.py:25`
- Modify: `backend/pipeline/evaluation/eval_ragas.py:34`
- Modify: `backend/pipeline/evaluation/compare_models_wandb.py:34`
- Modify: `backend/pipeline/mlops/evaluation_metrics.py:73`
- Test: `tests/pipeline/test_text_pipelines_target_the_llm_service.py`

**Interfaces:**
- Consumes: `LLM_API_URL` (Task 7).
- Produces: rien que les tâches suivantes consomment.

- [ ] **Step 1: Écrire le test qui échoue**

Un garde par balayage, pas six assertions ponctuelles : un septième appelant
texte ajouté demain doit être attrapé aussi.

```python
# tests/pipeline/test_text_pipelines_target_the_llm_service.py
"""Aucun générateur de texte ne doit encore composer le brain.

Le brain n'embarque plus Ollama depuis l'extraction du 2026-08-26. Un pipeline
resté sur BRAIN_API_URL échouerait à chaque exécution -- et ces pipelines
tournent en job nocturne, là où une panne est avalée par les logs.
"""

import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[2]

TEXT_GENERATING_MODULES = [
    "backend/pipeline/characters/extract_akinetix_attributes.py",
    "backend/pipeline/characters/refine_characters.py",
    "backend/pipeline/data_intelligence.py",
    "backend/pipeline/evaluation/eval_ragas.py",
    "backend/pipeline/evaluation/compare_models_wandb.py",
    "backend/pipeline/mlops/evaluation_metrics.py",
]


def test_no_text_pipeline_still_reads_brain_api_url():
    offenders = [
        path
        for path in TEXT_GENERATING_MODULES
        if "BRAIN_API_URL" in (ROOT / path).read_text(encoding="utf-8")
    ]
    assert not offenders, (
        f"{offenders} composent encore le brain, qui n'a plus de serveur de "
        "modèles. Chaque génération échouerait, en job nocturne, en silence."
    )


def test_they_read_llm_api_url_instead():
    for path in TEXT_GENERATING_MODULES:
        text = (ROOT / path).read_text(encoding="utf-8")
        assert re.search(r'getenv\(\s*"LLM_API_URL"', text), (
            f"{path} ne lit pas LLM_API_URL"
        )


def test_vision_consumers_are_left_alone():
    """PipelineSyncAdapter et workflows_client parlent au brain pour la synchro et
    la vision, qui y restent. Les repointer casserait la vision."""
    for path in (
        "backend/adapters/persistence/pipeline_sync_adapter.py",
        "backend/adapters/inference/workflows_client.py",
    ):
        text = (ROOT / path).read_text(encoding="utf-8")
        assert "LLM_API_URL" not in text
```

- [ ] **Step 2: Lancer le test pour vérifier qu'il échoue**

Run: `.venv/Scripts/python -m pytest tests/pipeline/test_text_pipelines_target_the_llm_service.py -v`
Expected: FAIL — les six modules listés dans `offenders`.

- [ ] **Step 3: Repointer les six modules**

Dans chacun, remplacer la lecture d'environnement. Exemple pour
`backend/pipeline/data_intelligence.py:25` — même forme partout, en conservant le
défaut local existant là où il y en a un :

```python
# Le brain n'embarque plus de serveur de modèles depuis l'extraction du LLM
# (2026-08-26) : la génération de texte vit sur animetix-llm.
BRAIN_URL = os.getenv("LLM_API_URL")
```

Pour les trois modules d'évaluation qui portent un repli local
(`eval_ragas.py:34`, `compare_models_wandb.py:34`, `evaluation_metrics.py:73`),
garder le repli tel quel — il vise un Ollama de poste de dev :

```python
brain_url = os.getenv("LLM_API_URL", "http://127.0.0.1:7861")
```

Renommer la variable locale `BRAIN_URL` en `LLM_URL` dans chaque module, et
propager le renommage à ses usages dans le même fichier.

- [ ] **Step 4: Lancer les tests**

Run: `.venv/Scripts/python -m pytest tests/pipeline/ -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/pipeline/ tests/pipeline/test_text_pipelines_target_the_llm_service.py
git commit -m "fix(pipeline): les six generateurs de texte composent animetix-llm"
```

---

### Task 9: Réduire le brain à la vision

**À ne faire qu'une fois `animetix-llm` déployé et vérifié en prod.** Tant que
ce n'est pas le cas, le brain reste la porte de secours.

**Files:**
- Modify: `deploy/Dockerfile.brain` (retrait des étages GGUF, d'Ollama, des quatre `ARG` de modèles)
- Modify: `backend/adapters/inference/brain_service.py` — retrait de `/generate` (l.215), `engine_for` (l.128), `_served_models` (l.103), `_engines` (l.99)
- Modify: `tests/deploy/test_brain_image_serves_a_model.py` (réduit)
- Delete: `tests/deploy/test_brain_model_tag_is_baked.py` (son objet est repris par `test_llm_model_tag_is_baked.py`)

**Interfaces:**
- Consumes: un `animetix-llm` vérifié en prod.
- Produces: une image brain de ~2 GB sans Ollama.

> **`brain_engine` RESTE.** C'est un `UnifiedInferenceAdapter` dont les routes
> vision dépendent par ses mixins : `ClipVisionMixin`, `CcipVisionMixin`,
> `VideoAnalysisMixin`, et le `vlm_mixin` qui charge **SmolVLM** via transformers
> pour `/vision/describe` et `/video/describe`. Aucun de ces chemins ne passe par
> Ollama. Le retirer casserait la vision.

- [ ] **Step 1: Écrire le test qui échoue**

Ajouter à `tests/deploy/test_brain_image_serves_a_model.py`, et **supprimer** de
ce fichier les tests devenus faux : `test_image_installs_a_model_server`,
`test_the_model_the_code_asks_for_is_actually_in_the_image`,
`test_ollama_is_pinned_to_a_version_the_cloud_run_driver_supports`,
`test_the_served_model_is_the_fine_tune_not_a_stock_one`,
`test_weights_are_baked_before_the_source_copy`,
`test_model_server_is_started_and_awaited_before_the_api`,
`test_ollama_host_matches_the_port_the_engine_dials`.

```python
def test_brain_no_longer_ships_a_model_server():
    """Le texte vit sur animetix-llm depuis le 2026-08-26. Garder Ollama ici,
    c'est garder ~12 GB de poids dans l'image et un second GPU réveillé pour rien."""
    assert "ollama" not in DOCKERFILE.lower()
    assert "merge_and_unload" not in DOCKERFILE, "l'étage de bake GGUF d'otaku a été retiré"


def test_brain_still_carries_the_vision_stack():
    """La réduction ne doit pas emporter la vision avec elle : brain_engine porte
    CLIP, CCIP et SmolVLM, et c'est tout ce que le service sert désormais."""
    service = (REPO_ROOT / "backend" / "adapters" / "inference" / "brain_service.py").read_text(
        encoding="utf-8"
    )
    assert "brain_engine" in service
    for route in ("/vision/embedding", "/vision/describe", "/video/describe"):
        assert route in service


def test_brain_no_longer_exposes_text_generation():
    service = (REPO_ROOT / "backend" / "adapters" / "inference" / "brain_service.py").read_text(
        encoding="utf-8"
    )
    assert '"/generate"' not in service
    assert "def engine_for" not in service
    assert "def _served_models" not in service
```

- [ ] **Step 2: Lancer le test pour vérifier qu'il échoue**

Run: `.venv/Scripts/python -m pytest tests/deploy/test_brain_image_serves_a_model.py -v`
Expected: FAIL sur les trois nouveaux tests.

- [ ] **Step 3: Réduire le Dockerfile du brain**

Retirer : les trois étages `gguf-tools` / `gguf-merge` / `gguf`, le bloc
`ARG OLLAMA_VERSION` + son `curl install.sh`, les quatre `ARG` de modèles
(`OLLAMA_MODEL`, `CONTROL_MODEL`, `GUARDRAIL_MODEL`, `GUARDRAIL_CANDIDATE_MODEL`),
le `COPY --from=gguf`, tout le bloc `RUN ... ollama create ... ollama pull ...`,
les variables d'environnement `OLLAMA_*`, et `zstd` des deux `apt-get` (il n'était
là que pour l'installateur Ollama).

Retirer aussi **les commentaires qui documentaient tout ça** — le long bloc
au-dessus des `ENV` qui explique `OLLAMA_HOST`, la note sur le pin de version,
celle sur le `TEMPLATE` ChatML. `test_brain_no_longer_ships_a_model_server`
asserte l'absence de la sous-chaîne `ollama` dans tout le fichier, casse comprise :
un commentaire orphelin décrivant une mécanique disparue est précisément ce qui
a fait perdre du temps sur le pin driver 535.

Remplacer le `CMD` final par :

```dockerfile
# Plus de serveur de modèles à attendre : le texte vit sur animetix-llm depuis le
# 2026-08-26. Le brain ne sert que la vision, dont les modèles (CLIP, CCIP,
# SmolVLM) se chargent paresseusement à la première requête via transformers.
CMD ["sh", "-c", "exec uvicorn adapters.inference.brain_service:app --host 0.0.0.0 --port ${PORT:-7861}"]
```

- [ ] **Step 4: Retirer l'aiguillage texte du service**

Dans `backend/adapters/inference/brain_service.py`, supprimer `_engines`,
`_served_models_cache`, `_served_models()`, `engine_for()`, la route `/generate`
et son import `GenerateRequest` s'il devient inutilisé. **Conserver**
`brain_engine` : les routes vision l'utilisent.

- [ ] **Step 5: Retirer le garde de tag devenu sans objet**

```bash
git rm tests/deploy/test_brain_model_tag_is_baked.py
```

Son objet — un tag servi doit être baké — est repris par
`tests/deploy/test_llm_model_tag_is_baked.py`, qui vise la bonne image.

- [ ] **Step 6: Lancer la suite de déploiement et d'adaptateurs**

Run: `.venv/Scripts/python -m pytest tests/deploy/ tests/adapters/ -v`
Expected: PASS

- [ ] **Step 7: Commit**

```bash
git add deploy/Dockerfile.brain backend/adapters/inference/brain_service.py tests/deploy/
git commit -m "refactor(brain): reduire a la vision, Ollama part avec le texte"
```

---

## Vérification finale

Après le déploiement manuel des deux images :

- [ ] `python scripts/deploy/gcp/deploy_llm.py`, puis poser l'`LLM_API_URL` imprimée sur le service web (`gcloud run services update animetix-web --update-env-vars=LLM_API_URL=...`).
- [ ] Sonde de bout en bout : un **vrai POST de génération** contre `animetix-llm`, pas un `/health`. Un `/health` ne mesure que la joignabilité et a déjà répondu « online » pendant deux semaines de panne totale.
- [ ] Vérifier dans les logs du nouveau service : `library=cuda`, `total="22.0 GiB"`, et le `CUDA0 model buffer size` cohérent avec les 16.8 GiB estimés. Un écart franc invalide le budget VRAM de la spec.
- [ ] Vérifier que le brain réduit répond toujours sur `/vision/embedding` et `/vision/describe`.
- [ ] `python scripts/deploy/gcp/deploy_brain.py` en dernier.
