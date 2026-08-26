#!/usr/bin/env bash
# scripts/training/probe_ollama_adapter.sh
#
# Question unique : l'Ollama epingle par deploy/Dockerfile.llm sait-il appliquer
# un LoRA GGUF sur une base qwen3_5 ? Tout le design de service en depend.
#
# A LANCER SUR LA MACHINE LOUEE, pas en local : il faut les 18 Go de la base.
set -euo pipefail

OLLAMA_VERSION="${OLLAMA_VERSION:-0.32.15}"   # doit rester egal a Dockerfile.llm
BASE_TAG="${BASE_TAG:-qwen3.8:27b}"
WORK="${WORK:-/workspace/probe}"
# Le script d'entrainement (Task 2) ecrit son adaptateur dans ./otaku-qwen38-27b-adapter
# (son output_dir), pas dans $WORK/adapter -- $WORK n'est utilise ici que pour
# l'outillage de conversion GGUF.
ADAPTER_DIR="${ADAPTER_DIR:-./otaku-qwen38-27b-adapter}"

echo "== 1. Ollama $OLLAMA_VERSION =="
curl -fsSL https://ollama.com/install.sh | OLLAMA_VERSION="$OLLAMA_VERSION" sh
ollama serve &
for _ in $(seq 1 60); do curl -fs http://127.0.0.1:11434/api/tags >/dev/null 2>&1 && break; sleep 1; done
ollama --version

echo "== 2. La base se charge-t-elle sur GPU ? =="
ollama pull "$BASE_TAG"
ollama run "$BASE_TAG" "dis bonjour" --verbose 2>&1 | tail -20

echo "== 3. LoRA jouet : quelques dizaines d'exemples, quelques minutes =="
SMOKE=1 python "$(dirname "$0")/train_otaku_qwen38.py"

echo "== 4. Conversion en GGUF =="
git clone --depth 1 https://github.com/ggml-org/llama.cpp "$WORK/llama.cpp"
pip install -r "$WORK/llama.cpp/requirements/requirements-convert_lora_to_gguf.txt"
python "$WORK/llama.cpp/convert_lora_to_gguf.py" \
  --base "$BASE_TAG" "$ADAPTER_DIR" --outfile "$WORK/toy-adapter.gguf"

echo "== 5. Ollama accepte-t-il l'ADAPTER ? =="
printf 'FROM %s\nADAPTER %s/toy-adapter.gguf\nPARAMETER num_ctx 4096\n' \
  "$BASE_TAG" "$WORK" > "$WORK/Modelfile"
ollama create probe-adapter -f "$WORK/Modelfile"
ollama run probe-adapter "dis bonjour" --verbose 2>&1 | tail -20
