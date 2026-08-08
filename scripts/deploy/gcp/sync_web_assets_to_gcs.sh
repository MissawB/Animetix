#!/usr/bin/env bash
#
# Mirror the deploy-critical binary assets to GCS so the prod web build can
# hydrate them WITHOUT a `git lfs fetch` (which exhausts the GitHub LFS
# bandwidth budget and blocked every deploy — "exceeded its LFS budget").
#
# These assets are still tracked in Git LFS for local dev; GCS is the source
# the Cloud Build `hydrate-web-assets` step reads (see cloudbuild.yaml).
#
# RUN THIS whenever data/processed, data/artifacts or the favicons change,
# BEFORE triggering a prod deploy. Requires gcloud/gsutil authenticated with
# write access to the project.
#
# Usage:
#   ./scripts/deploy/gcp/sync_web_assets_to_gcs.sh            # default bucket
#   ./scripts/deploy/gcp/sync_web_assets_to_gcs.sh my-bucket  # custom bucket
#
set -euo pipefail

BUCKET="${1:-animetix-deploy-assets}"
PROJECT="${GCP_PROJECT:-animetix}"
REGION="${GCP_REGION:-europe-west9}"

# Run from repo root regardless of where it's invoked from.
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
cd "$REPO_ROOT"

# Guard: refuse to upload Git LFS pointer stubs (would ship a broken image).
# A pointer file starts with "version https://git-lfs.github.com/spec/v1".
guard_hydrated() {
  local f="$1"
  if head -c 64 "$f" 2>/dev/null | grep -q 'git-lfs.github.com/spec'; then
    echo "ERROR: $f is a Git LFS pointer, not real data."
    echo "       Run 'git lfs pull' first (needs LFS bandwidth) so real files are uploaded."
    exit 1
  fi
}
guard_hydrated data/processed/combat_data.json
guard_hydrated frontend/public/favicon-32x32.png

# Create the bucket if it doesn't exist yet (idempotent).
if ! gsutil ls -b "gs://${BUCKET}" >/dev/null 2>&1; then
  echo "Creating bucket gs://${BUCKET} (${REGION}) ..."
  gsutil mb -p "$PROJECT" -l "$REGION" -b on "gs://${BUCKET}"
fi

echo "[1/3] Uploading data/processed ..."
gsutil -m rsync -r -d data/processed "gs://${BUCKET}/data/processed"

# json + npy (latent spaces, lookup maps) ET les .joblib du pre-filtre CPU du
# garde-fou. Ces derniers ne sont PAS dans git (.gitignore : data/artifacts/
# *.joblib) : ce rsync est leur SEUL chemin vers l'image web. Sans eux, l'etage
# CPU demarre arme mais sans modele, leve PromptClassifierUnavailableError a
# chaque requete — ce qui echoue ouvert, donc sans panne visible, la
# fonctionnalite ne fait simplement rien. Le `rsync -r` les prenait deja ; c'est
# maintenant ecrit, pour que ce ne soit plus un accident.
#
# SECURITE (contrainte globale 11) : ces .joblib sont du pickle, que
# `joblib.load` EXECUTE au chargement dans le conteneur web. L'acces en
# ECRITURE a ce bucket vaut donc l'execution de code en production.
echo "[2/3] Uploading data/artifacts (json + npy + joblib du garde-fou CPU) ..."
gsutil -m rsync -r -d data/artifacts "gs://${BUCKET}/data/artifacts"

echo "[3/3] Uploading favicons (frontend/public/*.png) ..."
gsutil -m cp frontend/public/*.png "gs://${BUCKET}/frontend/public/"

echo ""
echo "Done. gs://${BUCKET} is now the deploy source for the web build."
echo "Next: trigger a deploy — gh workflow run ci.yml -f deploy_to_prod=true --ref main"

# Rappel affiche tant que l'etage CPU du garde-fou n'a pas eu sa fenetre
# d'audit. Il est arme par defaut ; le mode ombre est le SEUL moyen de lire les
# textes qu'il aurait bloques avant de le laisser decider, et c'est une variable
# d'environnement, donc des minutes et aucun redeploiement.
if [ -f data/artifacts/prompt_guard_char_ngram.joblib ]; then
  echo ""
  echo "NOTE — pre-filtre CPU du garde-fou (prompt_guard_char_ngram.joblib) :"
  echo "  Il est ARME par defaut (GUARDRAIL_CPU_STAGE non defini => 'on')."
  echo "  Au PREMIER deploiement de cet etage, passer d'abord par le mode ombre :"
  echo "    gcloud run services update animetix-web --region europe-west9 \\"
  echo "      --update-env-vars GUARDRAIL_CPU_STAGE=shadow"
  echo "  ... quelques jours, lire AISafetyEvent(reasoning contains 'mode=shadow'),"
  echo "  puis --remove-env-vars GUARDRAIL_CPU_STAGE pour armer."
  echo "  Details : docs/DEPLOY_LFS_TO_GCS.md"
fi
