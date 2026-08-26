#!/usr/bin/env bash
# scripts/training/probe_ollama_adapter.sh
#
# Question unique : l'Ollama epingle par deploy/Dockerfile.llm sait-il appliquer
# un LoRA GGUF sur une base qwen3_5 ? Tout le design de service en depend.
#
# A LANCER SUR LA MACHINE LOUEE, pas en local : il faut les 18 Go de la base.
set -euo pipefail

OLLAMA_VERSION="${OLLAMA_VERSION:-0.32.15}"   # doit rester egal a Dockerfile.llm
BASE_TAG="${BASE_TAG:-qwen3.8:27b}"           # tag Ollama, sert a `ollama pull`/`run`
# Depot HF de la meme base, distinct de BASE_TAG : convert_lora_to_gguf.py attend
# un repertoire au format HF (config.json, tokenizer), pas un tag Ollama -- les
# deux-points de BASE_TAG n'y sont d'ailleurs pas valides comme identifiant.
BASE_MODEL="${BASE_MODEL:-Qwen/Qwen3.8-27B}"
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
# convert_lora_to_gguf.py ne lit du repertoire --base que la config et le
# tokenizer pour mapper les noms de tenseurs -- il ne charge jamais les poids
# pour un LoRA. On telecharge donc uniquement les fichiers de config : les
# poids pesent des dizaines de Go et le probe n'en a pas besoin. Les blobs
# d'`ollama pull` ne conviennent pas ici : ce sont des GGUF deja quantifies,
# illisibles par ce script qui attend un repertoire HF standard.
# Si une future version de llama.cpp exige malgre tout les poids pour cette
# base, il faudra tirer le depot HF complet (`hf download "$BASE_MODEL"
# --local-dir "$BASE_HF_DIR"` sans --include).
BASE_HF_DIR="$WORK/base-hf"
hf download "$BASE_MODEL" --local-dir "$BASE_HF_DIR" \
  --include "config.json" "*.json" "tokenizer*"
python "$WORK/llama.cpp/convert_lora_to_gguf.py" \
  --base "$BASE_HF_DIR" "$ADAPTER_DIR" --outfile "$WORK/toy-adapter.gguf"

echo "== 5. Ollama accepte-t-il l'ADAPTER ? =="
printf 'FROM %s\nADAPTER %s/toy-adapter.gguf\nPARAMETER num_ctx 4096\n' \
  "$BASE_TAG" "$WORK" > "$WORK/Modelfile"
ollama create probe-adapter -f "$WORK/Modelfile"
# Le code de sortie de `create`/`run` ne vaut pas verdict : les deux peuvent
# reussir (exit 0) alors que l'adaptateur produit du charabia (le
# "comportement erratique" documente par Ollama pour une base non supportee).
# Les trois criteres de la Task 1 Step 3 se lisent a l'oeil dans ce log, pas
# dans un code de retour -- ce projet a deja promu une revision morte pour
# avoir fait confiance a une sonde qui ne lisait qu'un code HTTP.
ollama run probe-adapter "dis bonjour" --verbose 2>&1 | tail -20
