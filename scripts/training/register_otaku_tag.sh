#!/usr/bin/env bash
# scripts/training/register_otaku_tag.sh
#
# Enregistre le tag Ollama que la barriere d'evaluation interroge.
#
# CE MAILLON MANQUAIT. `evaluate_otaku_adapter.py --finetune` avait pour defaut
# un nom de tag ecrit en dur, et AUCUN script du depot ne creait ce tag : la barriere
# serait partie en 404 Ollama a l'heure 25 -- apres l'entrainement, la
# conversion GGUF et la publication -- avec un message que rien en aval ne
# distingue d'une panne de service.
#
# A LANCER SUR LA MACHINE LOUEE, apres l'entrainement et la conversion GGUF
# (scripts/training/export_otaku_adapter.sh l'appelle). C'est la seule machine
# ou l'adaptateur GGUF, la base 18 Go et Ollama coexistent.
#
# Ce script ne touche PAS a deploy/Dockerfile.llm : y ajouter un `ADD` du GGUF
# rendrait l'image inconstructible tant que l'adaptateur n'est pas publie. Le
# bake du second tag est l'etape d'APRES la publication (spec, section 4).
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
EVALUATOR="$REPO_ROOT/scripts/training/evaluate_otaku_adapter.py"

GGUF="${GGUF:-./otaku-adapter.gguf}"
WORK="${WORK:-/workspace/export}"
MODELFILE="${MODELFILE:-$WORK/Modelfile.otaku}"

# Les deux tags sont DEMANDES a la barriere, pas recopies ici. Le tag
# fine-tune est le nom que la barriere interrogera ; le tag stock est celui
# que deploy/Dockerfile.llm bake, lu la-bas. Une valeur recopiee diverge au
# premier renommage, et on retombe exactement sur le defaut que ce script
# corrige : un tag interroge que personne ne cree.
FINETUNE_TAG="${FINETUNE_TAG:-$(python "$EVALUATOR" --print-finetune-tag)}"
BASE_TAG="${BASE_TAG:-$(python "$EVALUATOR" --print-stock-tag)}"

[ -n "$FINETUNE_TAG" ] || { echo "ERREUR: nom du tag fine-tune vide." >&2; exit 1; }
[ -n "$BASE_TAG" ] || { echo "ERREUR: nom du tag stock vide." >&2; exit 1; }

# `ollama create` sur un ADAPTER absent echoue avec un message qui parle de
# chemin, pas d'adaptateur -- et on l'aurait lu apres 25 h payees.
[ -f "$GGUF" ] || {
  echo "ERREUR: adaptateur GGUF introuvable ($GGUF)." >&2
  echo "  Il est produit par scripts/training/export_otaku_adapter.sh" >&2
  echo "  (convert_lora_to_gguf.py). Poser GGUF=... pour un autre chemin." >&2
  exit 1
}

GGUF_ABS="$(cd "$(dirname "$GGUF")" && pwd)/$(basename "$GGUF")"
mkdir -p "$(dirname "$MODELFILE")"

echo "== Modelfile : $FINETUNE_TAG = $BASE_TAG + ADAPTER $GGUF_ABS =="
# EXACTEMENT la forme que deploy/Dockerfile.llm bake pour le tag stock, plus la
# ligne ADAPTER. `TEMPLATE` et les `PARAMETER stop` ne sont PAS herites par un
# Modelfile derive (spec §1) : sans cadre ChatML, le modele genere jusqu'au
# bout de sa fenetre, le client abandonne a 90 s avec zero token, et la
# barriere imputerait ca a l'adaptateur. `num_ctx 4096` est le garde du budget
# VRAM, et la longueur sur laquelle l'adaptateur a ete entraine.
{ printf 'FROM %s\n' "$BASE_TAG"; \
  printf 'ADAPTER %s\n' "$GGUF_ABS"; \
  printf 'PARAMETER num_ctx 4096\n'; \
  printf 'PARAMETER stop "<|im_start|>"\nPARAMETER stop "<|im_end|>"\n'; \
  printf 'TEMPLATE """{{ if .System }}<|im_start|>system\n{{ .System }}<|im_end|>\n{{ end }}{{ if .Prompt }}<|im_start|>user\n{{ .Prompt }}<|im_end|>\n{{ end }}<|im_start|>assistant\n{{ .Response }}<|im_end|>\n"""\n'; \
} > "$MODELFILE"

echo "== ollama create $FINETUNE_TAG =="
ollama create "$FINETUNE_TAG" -f "$MODELFILE"

# On relit CE QUI A ETE ENREGISTRE, pas ce qu'on croit avoir ecrit. `ollama
# create` sort en 0 sur un Modelfile dont une erreur de quoting a avale le
# TEMPLATE -- et un tag sans ADAPTER sert la base nue sous un autre nom, ce que
# la barriere ne lirait que comme « zero divergence ».
EFFECTIVE="$WORK/Modelfile.otaku.effective"
mkdir -p "$(dirname "$EFFECTIVE")"
ollama show "$FINETUNE_TAG" --modelfile > "$EFFECTIVE"
grep -q 'ADAPTER' "$EFFECTIVE"
grep -q 'num_ctx 4096' "$EFFECTIVE"
grep -q 'PARAMETER stop' "$EFFECTIVE"
grep -q 'TEMPLATE' "$EFFECTIVE"
grep -q 'im_end' "$EFFECTIVE"

echo ""
echo "Tag enregistre : $FINETUNE_TAG (relu dans $EFFECTIVE)"
echo "C'est le tag que scripts/training/evaluate_otaku_adapter.py interroge"
echo "par defaut (--finetune). La barriere peut tourner."
