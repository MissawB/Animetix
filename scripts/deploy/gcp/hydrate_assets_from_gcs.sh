#!/usr/bin/env bash
# Hydrate un poste local avec le catalogue et les artefacts derives, depuis GCS.
#
# POURQUOI CE SCRIPT EXISTE. Depuis le 2026-09-11, data/processed/*.json,
# data/artifacts/*.json et data/artifacts/*.npy ne sont PLUS dans le depot :
# 118 Mo sur les 152 Mo de Git LFS, et c'est le catalogue tiers
# (AniList/TMDB/IGDB) que le depot n'a pas a redistribuer. La source de verite
# est gs://animetix-deploy-assets, deja utilisee par le build de production
# (etape `hydrate-web-assets` de cloudbuild.yaml). Ce script en est le miroir
# pour un poste de developpement : memes chemins, memes commandes.
#
# Un clone frais SANS cette etape a un data/processed vide : le pgvector
# adapter et sync_catalog ne trouvent rien, et 13 fichiers de tests lisent ces
# donnees. Lancer ce script apres le clone, puis a chaque fois que le catalogue
# est republie (scripts/deploy/gcp/sync_web_assets_to_gcs.sh, sens montant).
#
# Prerequis : gcloud authentifie sur le projet animetix (droit de lecture sur
# le bucket). Le bucket est PRIVE et doit le rester : c'est ce qui fait que
# sortir les donnees du depot ne les publie pas ailleurs.
#
# Usage :
#   ./scripts/deploy/gcp/hydrate_assets_from_gcs.sh            # bucket par defaut
#   ./scripts/deploy/gcp/hydrate_assets_from_gcs.sh mon-bucket

set -euo pipefail

BUCKET="${1:-animetix-deploy-assets}"

# Toujours depuis la racine du depot, quel que soit le cwd de l'appelant.
cd "$(git rev-parse --show-toplevel)"

if ! gsutil ls -b "gs://${BUCKET}" >/dev/null 2>&1; then
  echo "ERREUR : gs://${BUCKET} introuvable ou inaccessible." >&2
  echo "         Verifie 'gcloud auth list' et le projet actif (animetix)." >&2
  exit 1
fi

mkdir -p data/processed data/artifacts frontend/public

echo "[1/3] data/processed  <- gs://${BUCKET}/data/processed"
# -d : miroir exact, comme au build. Un fichier supprime du bucket disparait
# ici aussi -- c'est voulu, le bucket est la source de verite.
gsutil -m rsync -r -d "gs://${BUCKET}/data/processed" data/processed

echo "[2/3] data/artifacts  <- gs://${BUCKET}/data/artifacts"
gsutil -m rsync -r -d "gs://${BUCKET}/data/artifacts" data/artifacts

echo "[3/3] favicons        <- gs://${BUCKET}/frontend/public/*.png"
# cp sans -d : on ne touche pas au reste de frontend/public/.
gsutil -m cp "gs://${BUCKET}/frontend/public/*.png" frontend/public/

echo
echo "Hydrate : $(ls data/processed | wc -l) fichiers dans data/processed," \
     "$(ls data/artifacts | wc -l) dans data/artifacts."
