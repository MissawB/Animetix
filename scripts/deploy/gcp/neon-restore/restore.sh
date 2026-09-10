#!/bin/bash
# Restaure un dump `gcloud sql export sql` depuis GCS vers Neon, en flux.
#
# Variables attendues :
#   DUMP_URI  gs://bucket/chemin/dump.sql
#   NEON_URL  chaine de connexion Postgres DIRECTE (jamais celle du pooler :
#             pg_dump/pg_restore et les migrations exigent une session, or
#             Neon fait tourner PgBouncer en mode transaction)
set -euo pipefail

: "${DUMP_URI:?DUMP_URI manquant}"
: "${NEON_URL:?NEON_URL manquant}"

REST="${DUMP_URI#gs://}"
BUCKET="${REST%%/*}"
OBJECT="${REST#*/}"
OBJECT_ENC=$(python3 -c "import urllib.parse,sys;print(urllib.parse.quote(sys.argv[1],safe=''))" "$OBJECT")

echo "== cible : $(echo "$NEON_URL" | sed -E 's|.*@([^/?]+).*|\1|')"
echo "== source : $DUMP_URI"

TOKEN=$(curl -sSf -H "Metadata-Flavor: Google" \
  "http://metadata.google.internal/computeMetadata/v1/instance/service-accounts/default/token" \
  | python3 -c "import sys,json;print(json.load(sys.stdin)['access_token'])")

echo "== connectivite Cloud Run -> Neon =="
psql "$NEON_URL" -v ON_ERROR_STOP=1 -t -c "select 'ok ' || version();"

echo "== extension vector =="
psql "$NEON_URL" -v ON_ERROR_STOP=1 -c "CREATE EXTENSION IF NOT EXISTS vector;"

echo "== restauration en flux =="
# `pipefail` est deja actif : si curl ou le filtre echoue, le tube echoue,
# meme si psql a deja applique une partie du dump. Une restauration partielle
# doit se solder par une branche supprimee et recreee, jamais par un rejeu
# par-dessus.
curl -sSf -H "Authorization: Bearer $TOKEN" \
  "https://storage.googleapis.com/storage/v1/b/${BUCKET}/o/${OBJECT_ENC}?alt=media" \
  | python3 /app/neon_dump_rewrite.py \
  | psql "$NEON_URL" -v ON_ERROR_STOP=1 --quiet

echo "== controles de parite =="
# `GROUP BY 1 ORDER BY 2` echouait : la liste de selection ne compte qu'une
# colonne une fois la concatenation faite. Grouper et trier sur les vraies
# expressions.
psql "$NEON_URL" -t -c \
  "SELECT collection_name || ' = ' || count(*) FROM animetix_vectorrecord
   GROUP BY collection_name ORDER BY count(*) DESC;"
psql "$NEON_URL" -t -c \
  "SELECT 'migration la plus haute = ' || max(name) FROM django_migrations WHERE app = 'animetix';"
psql "$NEON_URL" -t -c \
  "SELECT 'tables publiques = ' || count(*) FROM information_schema.tables WHERE table_schema = 'public';"
psql "$NEON_URL" -t -c \
  "SELECT 'lignes totales (estimation) = ' || sum(n_live_tup) FROM pg_stat_user_tables;"

echo "== termine =="
