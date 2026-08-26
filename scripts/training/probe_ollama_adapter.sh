#!/usr/bin/env bash
# scripts/training/probe_ollama_adapter.sh
#
# Question unique : l'Ollama epingle par deploy/Dockerfile.llm sait-il appliquer
# un LoRA GGUF sur une base qwen3_5 ? Tout le design de service en depend.
#
# A LANCER SUR LA MACHINE LOUEE, pas en local : il faut les 18 Go de la base.
#
# NE LANCER CE SCRIPT QU'APRES UN VERDICT POSITIF DE
# scripts/training/probe_ollama_adapter_local.sh. Ce volet-la tranche deja,
# gratuitement, le mecanisme lui-meme (convert_lora_to_gguf.py sait convertir
# un LoRA qwen3_5, Ollama accepte l'ADAPTER resultant) avec une base 0.8B et un
# LoRA public. Ce que CE script-ci coute -- une carte louee -- n'a de sens que
# pour ce que le local ne peut pas prouver : la VRAM, le debit, et le
# comportement de l'adaptateur sur la VRAIE base 27B. Le lancer avant le volet
# local, c'est payer pour redecouvrir une reponse deja connue gratuitement.
#
# Ordre des etapes : le PAS CHER et l'INCONNU d'abord. L'outillage de conversion
# (deux minutes) porte le risque neuf du plan ; l'entrainement de fumee coute
# ~54 Go de telechargement et une heure de GPU. Un echec cher devient gratuit.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
DOCKERFILE_LLM="${DOCKERFILE_LLM:-$REPO_ROOT/deploy/Dockerfile.llm}"

# La version d'Ollama et le tag de base ne sont PAS des reglages du probe : ce
# sont les valeurs que deploy/Dockerfile.llm bake. Recopiees a la main, elles
# divergent au premier changement et le probe validerait alors une version que
# l'image ne sert pas. On les LIT donc dans le Dockerfile. Le repli reste ecrit
# ici pour rendre le script lancable hors du depot ; le garde statique
# tests/deploy/test_probe_matches_the_llm_image.py echoue s'il diverge.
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
# Tag Ollama, sert a `ollama pull`/`run`.
BASE_TAG="${BASE_TAG:-$(_arg_from_dockerfile OLLAMA_MODEL qwen3.8:27b)}"
# Depot HF de la meme base, distinct de BASE_TAG : convert_lora_to_gguf.py attend
# un repertoire au format HF (config.json, tokenizer), pas un tag Ollama -- les
# deux-points de BASE_TAG n'y sont d'ailleurs pas valides comme identifiant.
BASE_MODEL="${BASE_MODEL:-Qwen/Qwen3.8-27B}"
WORK="${WORK:-/workspace/probe}"
# Le script d'entrainement (Task 2) ecrit son adaptateur dans ./otaku-qwen38-27b-adapter
# (son output_dir), pas dans $WORK/adapter -- $WORK n'est utilise ici que pour
# l'outillage de conversion GGUF.
ADAPTER_DIR="${ADAPTER_DIR:-./otaku-qwen38-27b-adapter}"

echo "== 1. Ollama $OLLAMA_VERSION (valeur lue dans $DOCKERFILE_LLM) =="
curl -fsSL https://ollama.com/install.sh | OLLAMA_VERSION="$OLLAMA_VERSION" sh
ollama serve &
OLLAMA_READY=0
for _ in $(seq 1 60); do
  curl -fs http://127.0.0.1:11434/api/tags >/dev/null 2>&1 && { OLLAMA_READY=1; break; }
  sleep 1
done
# Sans ce test, l'absence de serveur ne se manifestait qu'une commande plus loin,
# avec un message sans rapport (`ollama pull` qui echoue a joindre 11434).
[ "$OLLAMA_READY" = 1 ] || {
  echo "ERREUR: ollama serve n'a pas repondu sur 11434 en 60 s." >&2
  exit 1
}
# Imprimer la version ne verifie rien : le verdict porterait sur une version que
# personne n'a lue. L'installateur peut servir autre chose que ce qu'on demande.
INSTALLED_VERSION="$(ollama --version 2>&1 | grep -oE '[0-9]+\.[0-9]+\.[0-9]+' | head -1)"
echo "ollama installe : $INSTALLED_VERSION (demande : $OLLAMA_VERSION)"
[ "$INSTALLED_VERSION" = "$OLLAMA_VERSION" ] || {
  echo "ERREUR: version installee ($INSTALLED_VERSION) != version demandee ($OLLAMA_VERSION)." >&2
  echo "  Le verdict porterait sur une version que l'image ne sert pas." >&2
  exit 1
}

# uv est indispensable a l'etape 4 (bloc PEP 723 du script d'entrainement). On
# le constate MAINTENANT, pas apres le pull de 18 Go.
command -v uv >/dev/null 2>&1 || {
  curl -LsSf https://astral.sh/uv/install.sh | sh
  export PATH="$HOME/.local/bin:$PATH"
}
command -v uv >/dev/null 2>&1 || { echo "ERREUR: uv introuvable apres installation." >&2; exit 1; }

echo "== 2. Outillage de conversion GGUF (le risque neuf, deux minutes) =="
# `git clone --depth 1` prend le master DU JOUR : c'est ici que vit l'inconnu du
# plan, pas dans l'entrainement. On le paie avant les ~54 Go de l'etape 4.
git clone --depth 1 https://github.com/ggml-org/llama.cpp "$WORK/llama.cpp"
pip install -r "$WORK/llama.cpp/requirements/requirements-convert_lora_to_gguf.txt"
# Telechargement config-only : convert_lora_to_gguf.py ne lit du repertoire
# --base que la config et le tokenizer. Le detail, et le repli si une future
# version de llama.cpp exigeait les poids, sont documentes une seule fois --
# dans scripts/training/export_otaku_adapter.sh.
BASE_HF_DIR="$WORK/base-hf"
hf download "$BASE_MODEL" --local-dir "$BASE_HF_DIR" \
  --include "config.json" "*.json" "tokenizer*"
# Pas de controle d'architecture ici : que convert_lora_to_gguf.py connaisse
# Qwen3_5ForConditionalGeneration est deja prouve, gratuitement, par
# scripts/training/probe_ollama_adapter_local.sh -- le refaire sur la machine
# louee paierait pour redecouvrir une reponse deja connue.

echo "== 3. La base se charge-t-elle sur GPU ? =="
ollama pull "$BASE_TAG"
ollama run "$BASE_TAG" "dis bonjour" --verbose 2>&1 | tail -20

echo "== 4. LoRA jouet : quelques dizaines d'exemples, quelques minutes =="
# `uv run` et non `python` : les dependances du script (torch, trl, peft,
# bitsandbytes) sont declarees dans son bloc PEP 723, que SEUL uv honore. Lance
# par un `python` nu sur une machine louee fraiche, il meurt en
# `ModuleNotFoundError: torch` -- apres le pull de 18 Go de l'etape 3.
SMOKE=1 uv run "$(dirname "$0")/train_otaku_qwen38.py"

echo "== 5. Conversion en GGUF =="
# `python` et non `uv run` ici : ce script-la n'a pas de bloc PEP 723, ses
# dependances ont ete installees dans l'environnement ambiant a l'etape 2.
python "$WORK/llama.cpp/convert_lora_to_gguf.py" \
  --base "$BASE_HF_DIR" "$ADAPTER_DIR" --outfile "$WORK/toy-adapter.gguf"

echo "== 6. Ollama accepte-t-il l'ADAPTER ? =="
# EXACTEMENT le Modelfile que la Task 5 bakera. TEMPLATE et PARAMETER stop ne
# sont PAS decoratifs et ne sont PAS herites par un Modelfile derive (spec §1,
# deploy/Dockerfile.llm:78-81) : sans cadre ChatML, le modele genere jusqu'au
# bout de sa fenetre. Or le troisieme critere du verdict est « produit du texte
# coherent » -- un adaptateur sain se lirait rouge.
{ printf 'FROM %s\n' "$BASE_TAG"; \
  printf 'ADAPTER %s/toy-adapter.gguf\n' "$WORK"; \
  printf 'PARAMETER num_ctx 4096\n'; \
  printf 'PARAMETER stop "<|im_start|>"\nPARAMETER stop "<|im_end|>"\n'; \
  printf 'TEMPLATE """{{ if .System }}<|im_start|>system\n{{ .System }}<|im_end|>\n{{ end }}{{ if .Prompt }}<|im_start|>user\n{{ .Prompt }}<|im_end|>\n{{ end }}<|im_start|>assistant\n{{ .Response }}<|im_end|>\n"""\n'; \
} > "$WORK/Modelfile"
ollama create probe-adapter -f "$WORK/Modelfile"
# On relit CE QUI A ETE ECRIT, pas ce qu'on croit avoir ecrit : une erreur de
# quoting qui avalerait le TEMPLATE ne se verrait autrement qu'en generation
# interminable, et serait imputee a l'adaptateur.
ollama show probe-adapter --modelfile > "$WORK/Modelfile.effective"
grep -q 'num_ctx 4096' "$WORK/Modelfile.effective"
grep -q 'PARAMETER stop' "$WORK/Modelfile.effective"
grep -q 'TEMPLATE' "$WORK/Modelfile.effective"
grep -q 'im_end' "$WORK/Modelfile.effective"
# Le code de sortie de `create`/`run` ne vaut pas verdict : les deux peuvent
# reussir (exit 0) alors que l'adaptateur produit du charabia (le
# "comportement erratique" documente par Ollama pour une base non supportee).
# Les trois criteres de la Task 1 Step 3 se lisent a l'oeil dans ce log, pas
# dans un code de retour -- ce projet a deja promu une revision morte pour
# avoir fait confiance a une sonde qui ne lisait qu'un code HTTP.
ollama run probe-adapter "dis bonjour" --verbose 2>&1 | tail -20
