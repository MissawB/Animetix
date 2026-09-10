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
STOCK_MODELFILE="${STOCK_MODELFILE:-$WORK/Modelfile.stock}"
FINETUNE_MODELFILE="${FINETUNE_MODELFILE:-$MODELFILE}"
mkdir -p "$(dirname "$FINETUNE_MODELFILE")" "$(dirname "$STOCK_MODELFILE")"

# Le cadre commun, emis par UN SEUL endroit. `TEMPLATE` et les `PARAMETER stop`
# ne sont PAS herites par un Modelfile derive (spec §1) : sans cadre ChatML, le
# modele genere jusqu'au bout de sa fenetre, le client abandonne a 90 s avec
# zero token, et la barriere imputerait ca a l'adaptateur. `num_ctx 4096` est
# le garde du budget VRAM, et la longueur sur laquelle l'adaptateur a ete
# entraine. C'est EXACTEMENT ce que deploy/Dockerfile.llm bake.
#
# Recopie des deux cotes, cette recette divergerait, et la barriere mesurerait
# cette divergence-la plutot que l'adaptateur.
# Le cadre vient de scripts/training/ollama_modelfile.py, et n'est plus
# recopie ici. Depuis le 2026-09-08 la barriere tourne aussi dans un job GPU
# dont le point d'entree est en Python (ce poste n'a que 8 Go de VRAM pour un
# modele de 17,7 Go) : deux copies auraient diverge en silence, et un cadre qui
# diverge ne casse rien -- il decale le verdict.
MODELFILE_PY="$REPO_ROOT/scripts/training/ollama_modelfile.py"
_modelfile_frame() {
  python "$MODELFILE_PY" --frame
}

# ---------------------------------------------------------------------------
# 1. LE TEMOIN. Sur la machine louee, le tag stock etait le `ollama pull` brut,
# avec le gabarit du registre -- alors qu'en production deploy/Dockerfile.llm
# le RECREE avec ce meme Modelfile cape (`ollama create "$OLLAMA_MODEL" -f
# /tmp/Modelfile.capped`, FROM lui-meme). La barriere comparait donc deux
# modeles encadres differemment.
#
# Deux degats, tous deux graves :
#   - toute difference systematique de gabarit rend `count_divergences` >= 1
#     AUTOMATIQUEMENT, ce qui desamorce la branche « Ollama ignore l'ADAPTER »
#     du message de NO-GO : elle ne pourrait plus jamais se declencher ;
#   - les comptes de corruption comparent deux encadrements differents, ce qui
#     biaise la marge de corruption_margin().
# Les deux cotes doivent ne differer QUE par la ligne ADAPTER. C'est toute la
# valeur d'un temoin.
#
# Recree EN PLACE (`FROM $BASE_TAG` vers `ollama create "$BASE_TAG"`), comme le
# Dockerfile : c'est le motif deja prouve en production.
# ---------------------------------------------------------------------------
# ---------------------------------------------------------------------------
# 0. LES PREREQUIS, repetes eux aussi.
#
# Ce script faisait `ollama create` sans jamais tirer la base. Or
# deploy/Dockerfile.llm fait pull PUIS create (lignes 91-97) : le motif prouve
# en production n'etait reproduit qu'a moitie. Le probe passait uniquement
# parce que LUI installe Ollama, le sert et tire la base avant de deleguer --
# le maillon neuf etait donc repete dans un environnement que la vraie chaine
# (export_otaku_adapter.sh) ne construit jamais. Ca echoue ferme, mais a
# l'heure 25 : apres l'entrainement, la conversion GGUF et le GPU paye.
#
# On n'INSTALLE pas Ollama ici -- ce serait une surprise dans un script
# d'export. On constate son absence tout de suite, avec un message qui dit
# quoi faire, au lieu de la decouvrir dans un « connection refused » sur 11434
# sans rapport visible avec l'adaptateur.
# ---------------------------------------------------------------------------
if ! curl -fs http://127.0.0.1:11434/api/tags >/dev/null 2>&1; then
  echo "ERREUR: aucun serveur Ollama ne repond sur 127.0.0.1:11434." >&2
  echo "  Ce script enregistre des tags : il lui faut un demon vivant." >&2
  echo "  Sur la machine louee : \`ollama serve &\` puis relancer." >&2
  echo "  (scripts/training/probe_ollama_adapter.sh l'installe et le sert.)" >&2
  exit 1
fi

# `pull` avant `create`, comme deploy/Dockerfile.llm. Idempotent : si la base
# est deja la, Ollama le dit et sort en 0.
echo "== 0. Base $BASE_TAG =="
ollama pull "$BASE_TAG"

echo "== 1. Temoin : $BASE_TAG recree avec le Modelfile de l'image =="
{ printf 'FROM %s\n' "$BASE_TAG"; _modelfile_frame; } > "$STOCK_MODELFILE"
ollama create "$BASE_TAG" -f "$STOCK_MODELFILE"

STOCK_EFFECTIVE="$WORK/Modelfile.stock.effective"
ollama show "$BASE_TAG" --modelfile > "$STOCK_EFFECTIVE"
grep -q 'num_ctx 4096' "$STOCK_EFFECTIVE"
grep -q 'PARAMETER stop' "$STOCK_EFFECTIVE"
grep -q 'TEMPLATE' "$STOCK_EFFECTIVE"
grep -q 'im_end' "$STOCK_EFFECTIVE"
# Le temoin ne doit porter AUCUN adaptateur. S'il en portait un, la barriere ne
# le lirait que comme « zero divergence » -- et conclurait a un fine-tune
# inerte alors que les deux cotes seraient adaptes.
if grep -q 'ADAPTER' "$STOCK_EFFECTIVE"; then
  echo "ERREUR: le tag temoin $BASE_TAG porte un ADAPTER." >&2
  echo "  La barriere comparerait deux modeles adaptes ; son verdict ne" >&2
  echo "  voudrait rien dire. Voir $STOCK_EFFECTIVE." >&2
  exit 1
fi

# ---------------------------------------------------------------------------
# 2. LE FINE-TUNE. Le stock PLUS une ligne, rien d'autre.
# ---------------------------------------------------------------------------
echo "== 2. Fine-tune : $FINETUNE_TAG = $BASE_TAG + ADAPTER $GGUF_ABS =="
{ printf 'FROM %s\n' "$BASE_TAG"; printf 'ADAPTER %s\n' "$GGUF_ABS"; _modelfile_frame; } > "$FINETUNE_MODELFILE"
ollama create "$FINETUNE_TAG" -f "$FINETUNE_MODELFILE"

# On relit CE QUI A ETE ENREGISTRE, pas ce qu'on croit avoir ecrit. `ollama
# create` sort en 0 sur un Modelfile dont une erreur de quoting a avale le
# TEMPLATE -- et un tag sans ADAPTER sert la base nue sous un autre nom, ce que
# la barriere ne lirait que comme « zero divergence ».
EFFECTIVE="$WORK/Modelfile.otaku.effective"
ollama show "$FINETUNE_TAG" --modelfile > "$EFFECTIVE"
grep -q 'ADAPTER' "$EFFECTIVE"
grep -q 'num_ctx 4096' "$EFFECTIVE"
grep -q 'PARAMETER stop' "$EFFECTIVE"
grep -q 'TEMPLATE' "$EFFECTIVE"
grep -q 'im_end' "$EFFECTIVE"

echo ""
echo "Temoin    : $BASE_TAG      (relu dans $STOCK_EFFECTIVE, sans ADAPTER)"
echo "Fine-tune : $FINETUNE_TAG  (relu dans $EFFECTIVE)"
echo "Les deux ne different que par la ligne ADAPTER. La barriere peut tourner :"
echo "  python scripts/training/evaluate_otaku_adapter.py"
