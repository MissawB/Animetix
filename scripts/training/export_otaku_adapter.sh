#!/usr/bin/env bash
# scripts/training/export_otaku_adapter.sh
#
# NE PAS fusionner sur Cloud Build : la chaine y tourne sur E2_HIGHCPU_32
# (32 Go de RAM), ce qui passait pour un 7B (~15 Go en fp16) mais pas pour un
# 27B (~54 Go). On exporte l'ADAPTATEUR SEUL depuis la machine d'entrainement,
# ou il ne pese que quelques centaines de Mo.
set -euo pipefail

ADAPTER_DIR="${ADAPTER_DIR:-./otaku-qwen38-27b-adapter}"
# Depot HF de la base : convert_lora_to_gguf.py attend un repertoire au format
# HF (config.json, tokenizer). Un tag Ollama comme "qwen3.8:27b" ne conviendrait
# pas ici -- ni chemin local, ni identifiant de depot HF valide (les deux-points
# n'y sont pas acceptes) -- mais ce script ne lance jamais Ollama et n'a donc
# pas besoin d'un tel tag.
#
# CE N'EST PLUS LE DEPOT SUR LEQUEL ON ENTRAINE. train_otaku_qwen38.py part
# depuis le 2026-08-27 d'un checkpoint deja quantifie
# (unsloth/Qwen3.8-27B-unsloth-bnb-4bit, 22,4 Go au lieu de ~54), sous la
# variable TRAIN_BASE_MODEL. Ici on garde les poids PLEINS parce que rien n'a
# prouve que convert_lora_to_gguf.py sache lire une config bnb-4bit (elle porte
# un quantization_config et des llm_int8_skip_modules qu'il n'a jamais eu a
# lire dans cette chaine), et parce que le probe local a tranche le mecanisme
# sur une config de poids pleins. L'adaptateur, lui, s'applique aux deux : les
# noms de modules sont identiques (bitsandbytes remplace nn.Linear par
# Linear4bit SOUS LE MEME NOM). Ne pas "aligner" les deux variables sans avoir
# d'abord mesure le convertisseur sur la config 4-bit.
BASE_MODEL="${BASE_MODEL:-Qwen/Qwen3.8-27B}"

# REFUS A L EXECUTION, miroir de celui de train_otaku_qwen38.py. Le garde
# statique ne lit que le littéral commité ci-dessus : un
# `export BASE_MODEL=unsloth/...-bnb-4bit` posé dans le shell de la machine
# louée donnerait la config 4-bit à convert_lora_to_gguf.py sans qu'aucun garde
# ne parle -- et ça ne se révélerait qu'à la conversion, APRES l'entraînement
# payé. On découpe le nom en segments (le point appartient au numéro de
# version, `-`/`_`/`:` séparent) et on refuse tout segment qui signe une
# quantification.
_base_segments="$(printf '%s' "${BASE_MODEL##*/}" | tr '[:upper:]' '[:lower:]' | tr -- '-_:' '   ')"
for _segment in $_base_segments; do
  case "$_segment" in
    bnb|4bit|8bit|int4|int8|nf4|fp4|awq|gptq|gguf)
      echo "ERREUR: BASE_MODEL=$BASE_MODEL est un depot QUANTIFIE." >&2
      echo "  Ici, BASE_MODEL est le depot de poids PLEINS dont" >&2
      echo "  convert_lora_to_gguf.py lit la config et le tokenizer. Rien n a" >&2
      echo "  prouve qu il sache lire une config bnb-4bit." >&2
      echo "  Le point de depart de l ENTRAINEMENT, lui, s appelle" >&2
      echo "  TRAIN_BASE_MODEL et vit dans train_otaku_qwen38.py." >&2
      echo "  Retirer BASE_MODEL de l environnement, ou le poser sur les poids" >&2
      echo "  pleins." >&2
      exit 1
      ;;
  esac
done
WORK="${WORK:-/workspace/export}"
OUT="${OUT:-./otaku-adapter.gguf}"
# LE DEPOT CANONIQUE. Ce script est le SEUL chemin du depot qui l'ecrive, et il
# ne le fait qu'apres un GO de la barriere (voir la fin du fichier).
REPO="${REPO:-MissawB/otaku-qwen38-27b-adapter}"

: "${HF_TOKEN:?HF_TOKEN absent -- le CLI hf est en svc-n8n (lecture seule), il faut le jeton d ecriture MissawB}"

REPO_ROOT="$(cd "$(dirname "$0")/../.." && pwd)"

# Le nom de la quarantaine est DERIVE du canonique, par le meme code que le
# script d'entrainement (scripts/training/hub_repos.py). Le recopier ici
# donnerait deux constantes a maintenir egales : au premier renommage de REPO,
# on promouvrait depuis un depot que personne n'alimente -- et `hf download`
# sur un depot vide echoue d'une facon qui ne ressemble en rien a un
# renommage.
QUARANTINE_REPO="${QUARANTINE_REPO:-$(python "$REPO_ROOT/scripts/training/hub_repos.py" --quarantine "$REPO")}"

mkdir -p "$WORK"

# ---------------------------------------------------------------------------
# D'OU VIENT L'ADAPTATEUR -- et ce script le DIT.
#
# L'hypothese d'origine (« l'adaptateur est dans ./otaku-qwen38-27b-adapter »)
# tenait sur une VM louee, ou l'export tournait sur la machine d'entrainement.
# Sur Hugging Face Jobs, l'entrainement est un job EPHEMERE : son disque
# n'existe plus quand l'export demarre, et l'export tourne ailleurs -- un autre
# job, ou ce poste. Le repli est le depot de quarantaine, ou les checkpoints
# ont ete pousses pendant l'entrainement.
#
# Le dire a voix haute n'est pas decoratif : convertir le mauvais adaptateur
# (celui d'un run precedent reste sur le disque) produit un GGUF qui se
# convertit, se charge et repond -- et la barriere mesurerait l'autre run.
# ---------------------------------------------------------------------------
if [ -f "$ADAPTER_DIR/adapter_model.safetensors" ]; then
  echo "Adaptateur : LOCAL ($ADAPTER_DIR)"
else
  echo "Adaptateur : QUARANTAINE ($QUARANTINE_REPO)"
  echo "  Aucun adaptateur local dans $ADAPTER_DIR : l entrainement a tourne"
  echo "  ailleurs (job HF Jobs ephemere, ou machine deja rendue)."
  ADAPTER_DIR="$WORK/adapter-from-quarantine"
  hf download "$QUARANTINE_REPO" --local-dir "$ADAPTER_DIR"
  echo "  Recupere dans $ADAPTER_DIR"
fi

# Le jeu retenu voyage avec l'adaptateur : lui aussi est ecrit sur le disque
# ephemere de l'entrainement. Sans lui, la barriere s'arrete en
# HeldOutUnusable APRES la conversion GGUF et l'enregistrement des tags. Le nom
# du fichier est demande a held_out.py, seul endroit qui le connaisse.
HELD_OUT_NAME="$(python "$REPO_ROOT/scripts/training/held_out.py" --print-default-name)"
if [ -z "${HELD_OUT_PATH:-}" ] && [ -f "$ADAPTER_DIR/$HELD_OUT_NAME" ]; then
  HELD_OUT_PATH="$ADAPTER_DIR/$HELD_OUT_NAME"
  echo "Jeu retenu : livre avec l adaptateur ($HELD_OUT_PATH)"
fi

# Garde de sante AVANT la conversion GGUF. Un pas d'entrainement divergent
# produit un adaptateur que convert_lora_to_gguf.py, ollama create et ollama
# run acceptent tous SANS AUCUNE ERREUR (code 0 partout) avant de generer du
# charabia -- verifie le 2026-08-26 sur un adaptateur public (8 tenseurs NaN,
# couche 7, attention q/k/v/o). Inutile de convertir puis publier un
# adaptateur empoisonne.
#
# Il tourne ICI meme si l'adaptateur vient de la quarantaine : celle-ci
# n'est protegee par aucun garde, c'est le sens du mot. Un checkpoint NaN peut
# parfaitement s'y trouver.
# --trained : ce script ne voit QUE des adaptateurs post-entrainement. Dans
# ce mode, des lora_B tous nuls cessent d etre un avertissement (etat normal
# a l initialisation PEFT) et deviennent un ECHEC -- ils signifient que rien
# n a ete appris, et un tel adaptateur se convertit, se publie et se sert
# sans que rien en aval ne le distingue de la base.
python "$REPO_ROOT/scripts/training/check_adapter_sane.py" "$ADAPTER_DIR" --trained

# Meme convention que probe_ollama_adapter.sh : l'outillage vit sous $WORK.
git clone --depth 1 https://github.com/ggml-org/llama.cpp "$WORK/llama.cpp"
pip install -r "$WORK/llama.cpp"/requirements/requirements-convert_lora_to_gguf.txt
# convert_lora_to_gguf.py ne lit du repertoire --base que la config et le
# tokenizer pour mapper les noms de tenseurs -- il ne charge jamais les poids
# pour un LoRA. On telecharge donc uniquement les fichiers de config : les
# poids pesent des dizaines de Go et l'export n'en a pas besoin. Les blobs
# d'`ollama pull` ne conviennent pas ici : ce sont des GGUF deja quantifies,
# illisibles par ce script qui attend un repertoire HF standard.
# Si une future version de llama.cpp exige malgre tout les poids pour cette
# base, il faudra tirer le depot HF complet (`hf download "$BASE_MODEL"
# --local-dir "$BASE_HF_DIR"` sans --include).
BASE_HF_DIR="$WORK/base-hf"
hf download "$BASE_MODEL" --local-dir "$BASE_HF_DIR" \
  --include "config.json" "*.json" "tokenizer*"
python "$WORK/llama.cpp/convert_lora_to_gguf.py" \
  --base "$BASE_HF_DIR" "$ADAPTER_DIR" --outfile "$OUT"

ls -la "$OUT"

# Enregistrement du tag AVANT la publication : c'est ce tag-la que la barriere
# d'evaluation interroge (`evaluate_otaku_adapter.py --finetune`), et jusqu'ici
# AUCUN script ne le creait -- la barriere serait partie en 404 Ollama a
# l'heure 25. Le faire avant l'upload permet aussi de rendre le go/no-go avant
# de publier quoi que ce soit.
GGUF="$OUT" WORK="$WORK" bash "$REPO_ROOT/scripts/training/register_otaku_tag.sh"

# LA BARRIERE, ET ELLE COMMANDE LA PUBLICATION.
#
# Ce script enchainait l'enregistrement du tag et `hf upload` sans rien entre
# les deux -- et personne, NULLE PART dans le depot, ne lancait
# evaluate_otaku_adapter.py. Le GGUF partait sur le Hub sans que le seul
# controle qui mesure le COMPORTEMENT ait tourne. C'est la meme famille que la
# publication qui precedait le garde NaN, un cran plus bas : la publication
# precedait le controle.
#
# La spec prescrit l'ordre enregistrement -> verdict GO -> publication ; c'est
# celui-ci. Aucune variable d'echappement n'est offerte : un `SKIP_GATE` finit
# toujours par etre pose « juste cette fois », a 25 h de GPU et deux heures du
# matin. Pour renoncer sciemment, on lance les etapes a la main.
GATE_ARGS=()
[ -n "${HELD_OUT_PATH:-}" ] && GATE_ARGS+=(--held-out "$HELD_OUT_PATH")
if ! python "$REPO_ROOT/scripts/training/evaluate_otaku_adapter.py" "${GATE_ARGS[@]}"; then
  echo "" >&2
  echo "NO-GO : rien n est promu." >&2
  echo "  Le depot canonique $REPO n a PAS ete touche -- ni par ce script, ni" >&2
  echo "  par l entrainement, qui ne peut pas l atteindre." >&2
  echo "" >&2
  echo "  OU EST L ARTEFACT : en quarantaine, sur $QUARANTINE_REPO." >&2
  echo "  CE QU IL N EST PAS : valide. Aucune barriere comportementale ne l a" >&2
  echo "  accepte ; la carte de ce depot le dit en premiere ligne. Ne pas le" >&2
  echo "  servir, ne pas le baker dans une image." >&2
  echo "" >&2
  echo "  Localement : le GGUF est converti ($OUT) et les deux tags Ollama" >&2
  echo "  sont enregistres -- on peut relire le verdict ci-dessus et rejouer" >&2
  echo "  la barriere seule sans repayer la conversion." >&2
  exit 1
fi

# ---------------------------------------------------------------------------
# GO. C'est ICI, et nulle part ailleurs dans le depot, que le depot canonique
# est ecrit.
#
# 1. PROMOTION de l'adaptateur PEFT, de la quarantaine vers le canonique.
#    --exclude n'est pas une precaution de style : la carte de la quarantaine
#    dit « ce contenu n a PAS passe la barriere et ne doit pas etre servi ».
#    Promue telle quelle, elle ferait du depot canonique un depot qui se
#    declare invalide, et le prochain lecteur ne saurait plus lequel des deux
#    croire. Le jeu retenu ne monte pas non plus : le publier a cote de
#    l'artefact invite a l'entrainer dessus au tour suivant.
# 2. Le GGUF, que le service consomme.
# ---------------------------------------------------------------------------
echo ""
echo "GO : promotion de $QUARANTINE_REPO vers $REPO"
HF_TOKEN="$HF_TOKEN" hf upload "$REPO" "$ADAPTER_DIR" . \
  --exclude "README.md" "checkpoint-*" "last-checkpoint*" "$HELD_OUT_NAME" \
  --commit-message "Promotion depuis $QUARANTINE_REPO apres GO de la barriere"
HF_TOKEN="$HF_TOKEN" hf upload "$REPO" "$OUT" "$(basename "$OUT")"
echo "Promu : $REPO (adaptateur PEFT + $(basename "$OUT"))"
