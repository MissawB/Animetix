#!/usr/bin/env bash
# scripts/training/probe_ollama_adapter_local.sh
#
# Meme question que scripts/training/probe_ollama_adapter.sh : Ollama sait-il
# appliquer un LoRA GGUF sur une base d'architecture qwen3_5 ? Mais ici SANS
# louer de carte : la base testee est qwen3.5:0.8b (~1,0 Go, servie par
# Ollama), et l'adaptateur n'est PAS un entrainement mais un LoRA PUBLIC de la
# meme architecture, nex1ff/Qwen3.5-0.8B-finetuned-LoRA-adapters (son
# adapter_config.json declare "base_model_class":
# "Qwen3_5ForConditionalGeneration").
#
# Ce que ce volet tranche gratuitement :
#   - convert_lora_to_gguf.py sait-il convertir un LoRA qwen3_5 ?
#   - `ollama create` / `ollama run` acceptent-ils l'ADAPTER resultant ?
# Ce qu'il NE tranche PAS : la VRAM, le debit et le comportement de
# l'adaptateur sur la VRAIE base 27B -- c'est le role du probe loue,
# scripts/training/probe_ollama_adapter.sh, qui ne doit se lancer qu'APRES un
# verdict positif ici (voir son en-tete).
#
# N'INSTALLE RIEN et N'EPINGLE RIEN : utilise l'Ollama deja present sur cette
# machine. La version installee est COMPAREE a celle epinglee par
# deploy/Dockerfile.llm mais un ecart ne fait qu'AVERTIR, jamais echouer --
# ce script teste un mecanisme, pas une version.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
DOCKERFILE_LLM="${DOCKERFILE_LLM:-$REPO_ROOT/deploy/Dockerfile.llm}"

# Meme lecture que probe_ollama_adapter.sh : la version epinglee est un FAIT
# de deploy/Dockerfile.llm, pas un reglage de ce script. Recopiee a la main,
# elle divergerait au premier changement.
_arg_from_dockerfile() {
  # $1 = nom de l'ARG a lire, $2 = repli explicite
  local value=""
  if [ -f "$DOCKERFILE_LLM" ]; then
    value="$(sed -n "s/^ARG $1=\\([^[:space:]]*\\).*/\\1/p" "$DOCKERFILE_LLM" | head -1)"
  fi
  if [ -z "$value" ]; then
    echo "AVERTISSEMENT: ARG $1 introuvable dans $DOCKERFILE_LLM -- repli sur $2" >&2
    value="$2"
  fi
  printf '%s' "$value"
}

OLLAMA_VERSION="${OLLAMA_VERSION:-$(_arg_from_dockerfile OLLAMA_VERSION 0.32.15)}"

# Base minuscule de la MEME architecture que la production (qwen3_5), pas le
# tag de production lui-meme : ~1,0 Go contre 18 Go, exactement ce qui rend ce
# volet gratuit.
LOCAL_BASE_TAG="${LOCAL_BASE_TAG:-qwen3.5:0.8b}"
# LoRA public de la meme architecture. Entraine sur les poids PLEINS de sa
# base -- pas sur le tag QUANTIFIE qu'on lui applique ici (voir
# l'avertissement obligatoire du verdict, etape 7).
ADAPTER_REPO="${ADAPTER_REPO:-nex1ff/Qwen3.5-0.8B-finetuned-LoRA-adapters}"
# Depot HF de la base DE L'ADAPTATEUR, distinct de LOCAL_BASE_TAG : comme dans
# probe_ollama_adapter.sh, convert_lora_to_gguf.py attend un repertoire au
# format HF (config.json, tokenizer), pas un tag Ollama.
ADAPTER_BASE_MODEL="${ADAPTER_BASE_MODEL:-unsloth/Qwen3.5-0.8B}"
WORK="${WORK:-${TMPDIR:-/tmp}/probe-local}"
mkdir -p "$WORK"

echo "== 1. Ollama local (deja installe -- rien n'est installe ni epingle ici) =="
command -v ollama >/dev/null 2>&1 || {
  echo "ERREUR: ollama introuvable sur cette machine." >&2
  echo "  Ce volet suppose un Ollama deja installe ; il n'en installe aucun." >&2
  exit 1
}
INSTALLED_VERSION="$(ollama --version 2>&1 | grep -oE '[0-9]+\.[0-9]+\.[0-9]+' | head -1)"
echo "ollama installe : $INSTALLED_VERSION (epingle par $DOCKERFILE_LLM : $OLLAMA_VERSION)"
if [ "$INSTALLED_VERSION" != "$OLLAMA_VERSION" ]; then
  echo "AVERTISSEMENT: version locale ($INSTALLED_VERSION) != version epinglee ($OLLAMA_VERSION)." >&2
  echo "  Ce probe teste un MECANISME (LoRA GGUF sur qwen3_5), pas une version -- on continue." >&2
fi

echo "== 2. ollama serve (reutilise s'il tourne deja) =="
OLLAMA_READY=0
curl -fs http://127.0.0.1:11434/api/tags >/dev/null 2>&1 && OLLAMA_READY=1
if [ "$OLLAMA_READY" != 1 ]; then
  ollama serve >"$WORK/ollama-serve.log" 2>&1 &
  for _ in $(seq 1 60); do
    curl -fs http://127.0.0.1:11434/api/tags >/dev/null 2>&1 && { OLLAMA_READY=1; break; }
    sleep 1
  done
fi
# Sans ce test, l'absence de serveur ne se manifesterait qu'une commande plus
# loin, avec un message sans rapport (`ollama pull` qui echoue a joindre 11434).
[ "$OLLAMA_READY" = 1 ] || {
  echo "ERREUR: ollama serve n'a pas repondu sur 11434 en 60 s." >&2
  exit 1
}

echo "== 3. Base minuscule, meme architecture (~1,0 Go) =="
ollama pull "$LOCAL_BASE_TAG"

echo "== 4. Outillage de conversion + adaptateur public + config de sa base =="
git clone --depth 1 https://github.com/ggml-org/llama.cpp "$WORK/llama.cpp"
pip install -r "$WORK/llama.cpp/requirements/requirements-convert_lora_to_gguf.txt"
ADAPTER_DIR="$WORK/adapter"
hf download "$ADAPTER_REPO" --local-dir "$ADAPTER_DIR"
# Telechargement config-only : convert_lora_to_gguf.py ne lit du repertoire
# --base que la config et le tokenizer. Le detail, et le repli si une future
# version de llama.cpp exigeait les poids, sont documentes une seule fois --
# dans scripts/training/export_otaku_adapter.sh.
BASE_HF_DIR="$WORK/base-hf"
hf download "$ADAPTER_BASE_MODEL" --local-dir "$BASE_HF_DIR" \
  --include "config.json" "*.json" "tokenizer*"

echo "== 4bis. Garde de sante -- l'adaptateur public contient-il un NaN ? =="
# C'est ce qui a failli condamner Ollama a tort la premiere fois : le premier
# essai de ce probe sortait "0000000000..." puis "@@@@@@...", et la base
# quantifiee ET Ollama ont ete suspectes en premier. Le coupable reel etait
# l'adaptateur public lui-meme -- 8 tenseurs entierement NaN, tous dans
# l'attention de la couche 7 (q, k, v, o -- matrices A et B), signature d'un
# pas d'entrainement divergent sauvegarde tel quel. convert_lora_to_gguf.py,
# ollama create et ollama run sortent TOUS en code 0 sur un adaptateur
# divergent : ce garde est ce qui aurait nomme le coupable en une minute au
# lieu d'une heure d'enquete.
python "$REPO_ROOT/scripts/training/check_adapter_sane.py" "$ADAPTER_DIR"

echo "== 5. Conversion en GGUF (premier maillon inconnu : llama.cpp sait-il ?) =="
if ! python "$WORK/llama.cpp/convert_lora_to_gguf.py" \
    --base "$BASE_HF_DIR" "$ADAPTER_DIR" --outfile "$WORK/local-adapter.gguf"; then
  echo "" >&2
  echo "VERDICT: ECHEC 1 -- CONVERSION GGUF. llama.cpp ne sait pas convertir ce LoRA qwen3_5." >&2
  echo "  Decision : le plan bascule sur le repli fusionne de la spec, sans depenser le GPU loue." >&2
  exit 1
fi

echo "== 6. Ollama accepte-t-il l'ADAPTER ? (second maillon inconnu) =="
# EXACTEMENT la forme du Modelfile que deploy/Dockerfile.llm bake et que
# scripts/training/probe_ollama_adapter.sh ecrit : un Modelfile derive
# n'herite ni de TEMPLATE ni de PARAMETER stop (spec S1). Tester une forme
# differente de celle servie ne prouverait rien sur l'image.
{ printf 'FROM %s\n' "$LOCAL_BASE_TAG"; \
  printf 'ADAPTER %s/local-adapter.gguf\n' "$WORK"; \
  printf 'PARAMETER num_ctx 4096\n'; \
  printf 'PARAMETER stop "<|im_start|>"\nPARAMETER stop "<|im_end|>"\n'; \
  printf 'TEMPLATE """{{ if .System }}<|im_start|>system\n{{ .System }}<|im_end|>\n{{ end }}{{ if .Prompt }}<|im_start|>user\n{{ .Prompt }}<|im_end|>\n{{ end }}<|im_start|>assistant\n{{ .Response }}<|im_end|>\n"""\n'; \
} > "$WORK/Modelfile"

if ! ollama create probe-local-adapter -f "$WORK/Modelfile"; then
  echo "" >&2
  echo "VERDICT: ECHEC 2 -- OLLAMA CREATE. Ollama refuse cet adaptateur qwen3_5." >&2
  echo "  Decision : le plan bascule sur le repli fusionne de la spec, sans depenser le GPU loue." >&2
  exit 1
fi
# On relit CE QUI A ETE ECRIT, pas ce qu'on croit avoir ecrit : une erreur de
# quoting qui avalerait le TEMPLATE ne se verrait autrement qu'en generation
# interminable, et serait imputee a l'adaptateur.
ollama show probe-local-adapter --modelfile > "$WORK/Modelfile.effective"
grep -q 'num_ctx 4096' "$WORK/Modelfile.effective"
grep -q 'PARAMETER stop' "$WORK/Modelfile.effective"
grep -q 'TEMPLATE' "$WORK/Modelfile.effective"
grep -q 'im_end' "$WORK/Modelfile.effective"

echo "== 7. Generation -- a lire a l'oeil =="
ollama run probe-local-adapter "dis bonjour" --verbose 2>&1 | tee "$WORK/generation.log"

cat <<EOF

== VERDICT ==
Trois echecs distincts auraient deja arrete ce script avant d'arriver ici :
  ECHEC 0 (GARDE DE SANTE)   -- adapter_model.safetensors contient un NaN/Inf.
    Verifie le 2026-08-26 : SANS ce garde, un tel adaptateur passe l'etape 5
    (conversion), l'etape 6 (ollama create) et l'etape 7 (ollama run) en
    sortant en code 0 partout, avant de generer du charabia -- c'est
    EXACTEMENT ce qui a failli condamner Ollama a tort au premier essai de ce
    probe. Voir scripts/training/check_adapter_sane.py.
  ECHEC 1 (CONVERSION GGUF)  -- llama.cpp ne sait pas convertir ce LoRA.
  ECHEC 2 (OLLAMA CREATE)    -- Ollama refuse l'adaptateur.
Un troisieme echec ne s'arrete PAS tout seul et se lit dans le log ci-dessus :
  ECHEC 3 (accepte mais CHARABIA) -- ollama create ET ollama run ont reussi
  (code de sortie 0) mais le texte genere est incoherent. C'est le
  "comportement erratique" que la documentation Ollama annonce pour une base
  non explicitement supportee : la commande peut passer sans que l'inference
  soit valide. Lire $WORK/generation.log ci-dessus a l'oeil.

AVERTISSEMENT OBLIGATOIRE -- le tag $LOCAL_BASE_TAG servi par Ollama est
QUANTIFIE (GGUF quantifie), alors que l'adaptateur $ADAPTER_REPO a ete
entraine sur les poids PLEINS de $ADAPTER_BASE_MODEL. Appliquer un LoRA sur
une base quantifiee est SUPPORTE mais degrade la fidelite de generation. Ce
probe est donc concluant sur le MECANISME (conversion + chargement de
l'ADAPTER) et PAS sur la QUALITE de generation : une sortie mediocre ici ne
signe pas un echec du mecanisme, et ne doit pas faire abandonner une approche
qui marche.
EOF
