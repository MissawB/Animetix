#!/bin/bash
# Volontairement minuscule : la configuration vit dans GCS, pas dans les
# métadonnées de l'instance. La changer devient un renvoi de fichiers plus un
# redémarrage, sans reconstruire la VM.
set -euo pipefail

BUCKET="gs://animetix-deploy-assets/suwayomi"
APP_DIR="/opt/suwayomi"
DATA_DIR="/mnt/suwayomi-data"
MARKER="${DATA_DIR}/.provisioned"
DISK="/dev/disk/by-id/google-suwayomi-data"

if ! command -v docker >/dev/null 2>&1; then
  apt-get update
  apt-get install -y docker.io docker-compose-v2 python3
fi

# Disque persistant : formaté au PREMIER démarrage seulement. `blkid` ne rend 0
# que si le disque porte déjà un système de fichiers — c'est ce qui empêche de
# réécraser les données à chaque réveil.
if ! blkid "${DISK}" >/dev/null 2>&1; then
  mkfs.ext4 -F "${DISK}"
fi
mkdir -p "${DATA_DIR}" /var/log/caddy
mountpoint -q "${DATA_DIR}" || mount "${DISK}" "${DATA_DIR}"

mkdir -p "${APP_DIR}"
gsutil -m rsync -r -d "${BUCKET}" "${APP_DIR}"

SUWAYOMI_TOKEN="$(gcloud secrets versions access latest --secret=suwayomi-token)"
export SUWAYOMI_TOKEN

cd "${APP_DIR}"
docker compose up -d

# Provisionnement au PREMIER démarrage seulement : l'opération est idempotente
# mais coûte une minute, et la rejouer à chaque réveil allongerait pour rien les
# 40-90 s que l'utilisateur attend déjà.
if [ ! -f "${MARKER}" ]; then
  python3 "${APP_DIR}/provision_extensions.py" && touch "${MARKER}"
fi

install -m 644 "${APP_DIR}/systemd/suwayomi-idle.service" /etc/systemd/system/
install -m 644 "${APP_DIR}/systemd/suwayomi-idle.timer" /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now suwayomi-idle.timer
