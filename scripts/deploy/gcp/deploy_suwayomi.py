"""Provisionne l'infrastructure de la VM Suwayomi, de façon idempotente.

Modes :
  --check    lecture seule : dit ce qui manque ; sort != 0 si une ressource
             manque. C'est le diagnostic à lancer quand le service ne répond
             plus.
  --dry-run  affiche les commandes gcloud sans les exécuter
  --apply    crée les ressources ; les créations tolèrent « already exists »

Création seule, jamais de suppression. Aucune valeur de secret n'est passée en
argument — même contrat que `bootstrap_infra.py`.

Ce script n'est PAS branché sur la CI, et il ne doit pas l'être : `deploy-to-prod`
ne construit que l'image web. C'est exactement ce qui a rendu le brain
indéployable pendant des semaines avec une CI verte. Un déploiement vert ne dit
rien de l'état de cette VM.
"""

import argparse
import shutil
import subprocess
import sys

PROJECT_ID = "animetix"
REGION = "europe-west9"
# `europe-west9-a` n'avait plus de capacité e2-small le 2026-08-25 : la création
# échoue sur `resource_availability`, pas sur un quota. Le sous-réseau étant
# RÉGIONAL, changer de zone ne modifie ni l'adressage ni le pare-feu.
ZONE = "europe-west9-b"
SUBNET = "default"
SUBNET_RANGE = "10.200.0.0/20"
IAP_RANGE = "35.235.240.0/20"

INSTANCE = "animetix-suwayomi"
ADDRESS = "animetix-suwayomi-ip"
DISK = "animetix-suwayomi-data"
SECRET = "suwayomi-token"
TAG = "suwayomi"
BUCKET_PREFIX = "gs://animetix-deploy-assets/suwayomi"
WEB_SERVICE_ACCOUNT = "836616987676-compute@developer.gserviceaccount.com"
# `e2-medium` et non `e2-small` : MESURÉ le 2026-08-26 avec les trois
# conteneurs en marche — Suwayomi 860 Mo, FlareSolverr 707 Mo, Caddy 28 Mo,
# soit ~1,6 Go plus l'OS. Sur 2 Go il ne reste aucune marge, et FlareSolverr
# lance des Chrome qui font des pointes. La machine dormant l'essentiel du
# temps, l'écart de facture se compte en dollars par mois.
MACHINE_TYPE = "e2-medium"

# `-x` exclut les caches Python : sans lui, un `py_compile` local expédie des
# `.pyc` compilés pour une AUTRE version de Python sur la VM, et `-d` les y
# maintient. Ils ne cassent rien mais brouillent le diagnostic.
RSYNC_CMD = [
    "gsutil",
    "-m",
    "rsync",
    "-r",
    "-d",
    "-x",
    r"^__pycache__/.*|.*/__pycache__/.*|.*\.pyc$",
    "deploy/suwayomi",
    BUCKET_PREFIX,
]


def run(cmd, check=True, capture=True):
    resolved = shutil.which(cmd[0])
    if resolved:
        cmd[0] = resolved
    print(f"Running: {' '.join(cmd)}")
    result = subprocess.run(cmd, text=True, capture_output=capture)
    if result.returncode != 0 and check:
        print(result.stdout)
        print(result.stderr, file=sys.stderr)
        sys.exit(result.returncode)
    return result


def exists(cmd):
    return run(cmd, check=False).returncode == 0


CHECKS = {
    "adresse interne statique": [
        "gcloud",
        "compute",
        "addresses",
        "describe",
        ADDRESS,
        f"--region={REGION}",
        f"--project={PROJECT_ID}",
    ],
    "disque de données": [
        "gcloud",
        "compute",
        "disks",
        "describe",
        DISK,
        f"--zone={ZONE}",
        f"--project={PROJECT_ID}",
    ],
    "instance": [
        "gcloud",
        "compute",
        "instances",
        "describe",
        INSTANCE,
        f"--zone={ZONE}",
        f"--project={PROJECT_ID}",
    ],
    "pare-feu deny-all": [
        "gcloud",
        "compute",
        "firewall-rules",
        "describe",
        f"{TAG}-deny-all",
        f"--project={PROJECT_ID}",
    ],
    "pare-feu allow-vpc": [
        "gcloud",
        "compute",
        "firewall-rules",
        "describe",
        f"{TAG}-allow-vpc",
        f"--project={PROJECT_ID}",
    ],
    "pare-feu allow-iap": [
        "gcloud",
        "compute",
        "firewall-rules",
        "describe",
        f"{TAG}-allow-iap",
        f"--project={PROJECT_ID}",
    ],
    "secret du jeton": [
        "gcloud",
        "secrets",
        "describe",
        SECRET,
        f"--project={PROJECT_ID}",
    ],
}


def check():
    missing = [label for label, cmd in CHECKS.items() if not exists(cmd)]
    print()
    for label in CHECKS:
        print(f"  {'MANQUANT' if label in missing else 'ok      '}  {label}")
    return 1 if missing else 0


def firewall_commands():
    """Les règles de pare-feu, à créer AVANT la machine.

    `default-allow-ssh` et `default-allow-rdp` couvrent `0.0.0.0/0` **sans tag
    cible** : elles s'appliquent donc à toute instance du projet. La VM ayant
    une IP externe (nécessaire pour atteindre les sources et le dépôt
    d'extensions), la créer avant le refus large exposerait son port 22 à
    Internet pendant l'intervalle.

    Les priorités basses gagnent : le refus à 1000 couvre les règles par défaut
    à 65534, et les deux autorisations ciblées à 900 passent devant lui.
    """
    return [
        [
            "gcloud",
            "compute",
            "firewall-rules",
            "create",
            f"{TAG}-deny-all",
            "--direction=INGRESS",
            "--priority=1000",
            "--action=DENY",
            "--rules=all",
            "--source-ranges=0.0.0.0/0",
            f"--target-tags={TAG}",
            "--network=default",
            f"--project={PROJECT_ID}",
        ],
        [
            "gcloud",
            "compute",
            "firewall-rules",
            "create",
            f"{TAG}-allow-vpc",
            "--direction=INGRESS",
            "--priority=900",
            "--action=ALLOW",
            "--rules=tcp:4567",
            f"--source-ranges={SUBNET_RANGE}",
            f"--target-tags={TAG}",
            "--network=default",
            f"--project={PROJECT_ID}",
        ],
        [
            "gcloud",
            "compute",
            "firewall-rules",
            "create",
            f"{TAG}-allow-iap",
            "--direction=INGRESS",
            "--priority=900",
            "--action=ALLOW",
            "--rules=tcp:22",
            f"--source-ranges={IAP_RANGE}",
            f"--target-tags={TAG}",
            "--network=default",
            f"--project={PROJECT_ID}",
        ],
    ]


def storage_commands():
    return [
        # Adresse STATIQUE : elle doit rester valable pendant que l'instance
        # dort, puisque `SUWAYOMI_URL` est figée dans la configuration Cloud Run.
        [
            "gcloud",
            "compute",
            "addresses",
            "create",
            ADDRESS,
            f"--region={REGION}",
            f"--subnet={SUBNET}",
            "--purpose=GCE_ENDPOINT",
            f"--project={PROJECT_ID}",
        ],
        # `auto-delete=no` sur l'attachement plus bas : supprimer l'instance ne
        # doit PAS emporter la bibliothèque et les extensions.
        [
            "gcloud",
            "compute",
            "disks",
            "create",
            DISK,
            f"--zone={ZONE}",
            "--size=20GB",
            "--type=pd-balanced",
            f"--project={PROJECT_ID}",
        ],
    ]


def instance_command(internal_ip):
    return [
        "gcloud",
        "compute",
        "instances",
        "create",
        INSTANCE,
        f"--zone={ZONE}",
        f"--machine-type={MACHINE_TYPE}",
        "--image-family=debian-12",
        "--image-project=debian-cloud",
        "--boot-disk-size=20GB",
        f"--disk=name={DISK},device-name=suwayomi-data,mode=rw,auto-delete=no",
        f"--private-network-ip={internal_ip}",
        f"--subnet={SUBNET}",
        f"--tags={TAG}",
        # `cloud-platform` : la VM lit le jeton dans Secret Manager et
        # synchronise `deploy/suwayomi/` depuis GCS au démarrage.
        "--scopes=https://www.googleapis.com/auth/cloud-platform",
        "--metadata-from-file=startup-script=deploy/suwayomi/startup-script.sh",
        f"--project={PROJECT_ID}",
    ]


def create_tolerating_existing(cmd):
    result = run(cmd, check=False)
    stderr = result.stderr or ""
    if result.returncode != 0 and "already exists" not in stderr:
        print(stderr, file=sys.stderr)
        sys.exit(result.returncode)
    if "already exists" in stderr:
        print("  (déjà présent, ignoré)")


def apply():
    for cmd in firewall_commands() + storage_commands():
        create_tolerating_existing(cmd)

    internal_ip = run(
        [
            "gcloud",
            "compute",
            "addresses",
            "describe",
            ADDRESS,
            f"--region={REGION}",
            f"--project={PROJECT_ID}",
            "--format=value(address)",
        ]
    ).stdout.strip()

    create_tolerating_existing(instance_command(internal_ip))

    # Les métadonnées sont fixées à la CRÉATION : sans cette mise à jour, une
    # correction du script d'amorçage n'atteindrait jamais une instance qui
    # existe déjà, et `--apply` semblerait pourtant réussir. C'est le même
    # piège que « la CI est verte mais le brain n'est pas redéployé ».
    run(
        [
            "gcloud",
            "compute",
            "instances",
            "add-metadata",
            INSTANCE,
            f"--zone={ZONE}",
            f"--project={PROJECT_ID}",
            "--metadata-from-file=startup-script=deploy/suwayomi/startup-script.sh",
        ]
    )
    run(RSYNC_CMD)

    print(
        "\nLe script d'amorçage a changé ? Il n'est rejoué qu'au prochain "
        "démarrage. Pour l'appliquer tout de suite :\n"
        f"  gcloud compute ssh {INSTANCE} --zone={ZONE} --project={PROJECT_ID} "
        "--tunnel-through-iap --command='sudo google_metadata_script_runner startup'"
    )

    print("\n--- Reste à faire à la main (le script ne manipule aucun secret) ---")
    print("1. Créer le secret si absent :")
    print(f"   gcloud secrets create {SECRET} --project={PROJECT_ID} --data-file=-")
    print("2. Autoriser le service web à lire l'état de la VM et à la démarrer :")
    print(
        f"   gcloud compute instances add-iam-policy-binding {INSTANCE} "
        f"--zone={ZONE} --project={PROJECT_ID} "
        f"--member=serviceAccount:{WEB_SERVICE_ACCOUNT} "
        "--role=roles/compute.instanceAdmin.v1"
    )
    print("3. Câbler animetix-web :")
    print(
        "   gcloud run services update animetix-web --region=europe-west9 "
        f"--project={PROJECT_ID} --update-env-vars="
        f"SUWAYOMI_URL=http://{internal_ip}:4567,SUWAYOMI_LIFECYCLE=gce,"
        f"SUWAYOMI_GCE_PROJECT={PROJECT_ID},SUWAYOMI_GCE_ZONE={ZONE},"
        f"SUWAYOMI_GCE_INSTANCE={INSTANCE} "
        f"--update-secrets=SUWAYOMI_PASSWORD={SECRET}:latest"
    )
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--check", action="store_true")
    group.add_argument("--dry-run", action="store_true")
    group.add_argument("--apply", action="store_true")
    args = parser.parse_args()

    if args.check:
        return check()
    if args.dry_run:
        for cmd in firewall_commands() + storage_commands():
            print(" ".join(cmd))
        print(" ".join(instance_command("<IP de l'adresse statique>")))
        print(" ".join(RSYNC_CMD))
        return 0
    return apply()


if __name__ == "__main__":
    sys.exit(main())
