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
  apt-get install -y docker.io
fi

# Compose v2 n'est PAS empaqueté dans Debian 12 : `docker-compose-v2` n'existe
# pas dans bookworm (seul le v1 déprécié y est). Le script mourait ici avec
# `E: Unable to locate package` et `set -e` emportait tout le reste — constaté
# au premier démarrage réel le 2026-08-25. On pose donc le greffon officiel,
# ÉPINGLÉ, et seulement s'il manque : le télécharger à chaque réveil
# allongerait pour rien les 40-90 s que l'utilisateur attend déjà.
COMPOSE_PLUGIN="/usr/local/lib/docker/cli-plugins/docker-compose"
COMPOSE_VERSION="v2.29.7"
if [ ! -x "${COMPOSE_PLUGIN}" ]; then
  mkdir -p "$(dirname "${COMPOSE_PLUGIN}")"
  curl -fsSL -o "${COMPOSE_PLUGIN}"     "https://github.com/docker/compose/releases/download/${COMPOSE_VERSION}/docker-compose-linux-x86_64"
  chmod +x "${COMPOSE_PLUGIN}"
fi

# Disque persistant : formaté au PREMIER démarrage seulement. `blkid` ne rend 0
# que si le disque porte déjà un système de fichiers — c'est ce qui empêche de
# réécraser les données à chaque réveil.
if ! /sbin/blkid "${DISK}" >/dev/null 2>&1; then
  /sbin/mkfs.ext4 -F "${DISK}"
fi
mkdir -p "${DATA_DIR}" /var/log/caddy
mountpoint -q "${DATA_DIR}" || mount "${DISK}" "${DATA_DIR}"

# Le conteneur Suwayomi tourne sous l'UID 1000 (`suwayomi`), pas root : un
# disque fraîchement formaté appartient à root:root et le serveur boucle sur
# « Permission denied » en tentant d'écrire son server.conf. Constaté au premier
# démarrage réel le 2026-08-25 — la sonde ne l'avait pas montré, elle n'avait
# aucun volume monté.
# La garde évite un `chown -R` sur une bibliothèque qui grossira : on ne
# corrige que si le point de montage n'appartient pas déjà à l'UID attendu.
SUWAYOMI_UID=1000
if [ "$(stat -c '%u' "${DATA_DIR}")" != "${SUWAYOMI_UID}" ]; then
  chown -R "${SUWAYOMI_UID}:${SUWAYOMI_UID}" "${DATA_DIR}"
fi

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
