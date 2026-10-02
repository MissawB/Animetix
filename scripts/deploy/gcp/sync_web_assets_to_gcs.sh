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

# Garde: le modele du pre-filtre CPU du garde-fou est gitignore
# (.gitignore : data/artifacts/*.joblib), donc ABSENT de tout clone frais.
# Le `rsync -d` de l'etape 2 miroite les suppressions : lancer cette etape sans
# le .joblib EFFACERAIT le modele du bucket. Le deploiement suivant serait vert,
# l'etage se desactiverait proprement (design 7.2) et le garde-fou ne ferait
# plus rien -- sans panne visible. On refuse plutot que de supprimer.
GUARDRAIL_ARTIFACT="data/artifacts/prompt_guard_char_ngram.joblib"
if [ ! -f "$GUARDRAIL_ARTIFACT" ]; then
  if [ "${ALLOW_MISSING_GUARDRAIL_ARTIFACT:-0}" = "1" ]; then
    echo "AVERTISSEMENT: $GUARDRAIL_ARTIFACT est absent, et le contournement"
    echo "               ALLOW_MISSING_GUARDRAIL_ARTIFACT=1 est pose."
    echo "               Le bucket va donc PERDRE ce modele s'il s'y trouvait."
    echo "               Le pre-filtre CPU du garde-fou sera INERTE en prod."
    echo ""
  else
    echo "ERREUR: $GUARDRAIL_ARTIFACT est absent."
    echo "        Ce fichier n'est pas dans git : ce script est son SEUL chemin"
    echo "        vers l'image web. Le 'rsync -d' de l'etape 2 l'effacerait du"
    echo "        bucket, et le pre-filtre CPU du garde-fou repartirait inerte"
    echo "        en prod derriere un deploiement vert."
    echo ""
    echo "        Le regenerer :"
    echo "          python scripts/benchmark/prompt_guard/train.py"
    echo ""
    echo "        Ou synchroniser le reste en connaissance de cause :"
    echo "          ALLOW_MISSING_GUARDRAIL_ARTIFACT=1 $0"
    exit 1
  fi
fi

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

# TOUS les PNG de frontend/public, sous-dossiers compris (img/logo, img/modes,
# img/forge/styles, img/ui, img/sponsors...). Jusqu'au 2026-10-02 seuls les
# favicons de la racine montaient (`cp frontend/public/*.png`) : le premier
# deploiement par la CI depuis des semaines a livre 51 pointeurs LFS de 130
# octets servis en image/png -- logo, cartes des modes de jeu, styles de la
# Forge, tous casses en prod derriere un deploiement vert.
echo "[3/3] Uploading frontend/public/**/*.png ..."
while IFS= read -r -d '' png; do
  guard_hydrated "$png"
done < <(find frontend/public -name '*.png' -print0)
# Sans -d : on n'efface rien du bucket ; -x garde uniquement les .png.
gsutil -m rsync -r -x '^(?!.*\.png$).*' frontend/public "gs://${BUCKET}/frontend/public"

echo ""
echo "Done. gs://${BUCKET} is now the deploy source for the web build."
echo "Next: trigger a deploy — gh workflow run ci.yml -f deploy_to_prod=true --ref main"

# Rappel affiche tant que l'etage CPU du garde-fou n'a pas eu sa fenetre
# d'audit. Il est arme par defaut ; le mode ombre est le SEUL moyen de lire les
# textes qu'il aurait bloques avant de le laisser decider, et c'est une variable
# d'environnement, donc des minutes et aucun redeploiement.
#
# Plus de `if [ -f ...joblib ]` : la garde du haut a deja tranche ce cas, donc
# le test etait mort. Les DEUX variables se posent explicitement --
# GUARDRAIL_CPU_SHADOW_SAMPLE_RATE vaut deja 1.0 par defaut, mais une
# instruction obligatoire ne s'appuie pas sur un defaut qu'un reglage anterieur
# a pu changer. C'est la formulation unique de docs/DEPLOY_LFS_TO_GCS.md et du
# design 4.5 ter.
echo ""
echo "NOTE — pre-filtre CPU du garde-fou (prompt_guard_char_ngram.joblib) :"
echo "  Il est ARME par defaut (GUARDRAIL_CPU_STAGE non defini => 'on')."
echo "  Au PREMIER deploiement de cet etage, passer d'abord par le mode ombre :"
echo "    gcloud run services update animetix-web --region europe-west9 \\"
echo "      --update-env-vars GUARDRAIL_CPU_STAGE=shadow,GUARDRAIL_CPU_SHADOW_CLEAR_SAMPLE_RATE=0.05,GUARDRAIL_CPU_SHADOW_SAMPLE_RATE=1.0"
echo "  ... quelques jours, puis lire les echantillons par la COLONNE"
echo "  (migration 0061, pas une sous-chaine de texte libre) :"
echo "    AISafetyEvent.objects.filter(shadow=True)"
echo "  puis --remove-env-vars GUARDRAIL_CPU_STAGE pour armer."
echo "  Details : docs/DEPLOY_LFS_TO_GCS.md"
