# Image jetable : restaure un dump Cloud SQL depuis GCS vers Neon.
#
# Elle existe parce que le poste de developpement ne sort que sur le port 443
# (mesure du 2026-09-10 : 5432 et 22 en delai d'attente, 443 en 29 ms). Elle
# emprunte donc EXACTEMENT le chemin reseau de la production -- Cloud Run
# europe-west9 vers Neon eu-central-1 -- et le prouve du meme coup.
#
# Contexte de construction attendu : scripts/deploy/gcp/
#   gcloud builds submit scripts/deploy/gcp --config scripts/deploy/gcp/neon-restore/cloudbuild.yaml
FROM postgres:15-alpine

RUN apk add --no-cache bash python3 curl

COPY neon_dump_rewrite.py /app/neon_dump_rewrite.py
COPY neon-restore/restore.sh /app/restore.sh
RUN chmod +x /app/restore.sh

ENTRYPOINT ["/app/restore.sh"]
