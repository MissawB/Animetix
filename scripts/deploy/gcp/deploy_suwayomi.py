"""Provisionne l'infrastructure de la VM Suwayomi, de façon idempotente.

Modes :
  --check    lecture seule : dit ce qui manque ; sort != 0 si une ressource
             manque. C'est le diagnostic à lancer quand le service ne répond
             plus.
  --dry-run  affiche les commandes gcloud sans les exécuter
  --apply    crée les ressources ; les créations tolèrent « already exists »

Options, pour tous les modes :
  --zone          zone cible (défaut : europe-west9-c)
  --machine-type  gabarit de la VM (défaut : e2-medium)

Pourquoi en argument : deux pénuries de capacité en dix-sept jours
(`europe-west9-a` le 2026-08-25, `europe-west9-b` le 2026-09-11, toutes deux
sur la famille e2). Changer de zone ou de gabarit doit être une ligne de
commande, pas une édition du script.

ATTENTION, le disque de données est ZONAL. Dans une autre zone, `disks create`
ne dirait pas « already exists » : il créerait un disque NEUF et VIDE, et la VM
démarrerait sur une bibliothèque vide sans un mot. `--apply` refuse donc de
travailler si le disque existe ailleurs, et imprime les commandes de snapshot.
Changer de gabarit, lui, se fait à froid sur l'instance existante :
  gcloud compute instances set-machine-type animetix-suwayomi --zone=... --machine-type=...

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
# Historique des pénuries (`resource_availability`, jamais un quota) :
#   2026-08-25  west9-a  plus de e2-small          -> création en b
#   2026-09-11  west9-b  e2-medium, e2-standard-2, n2-standard-2 tous refusés ;
#               west9-c  e2-medium, t2d, n2d refusés ; c3-standard-4 a pris
#               -> déménagement en c par snapshot
# Le sous-réseau étant RÉGIONAL, changer de zone ne modifie ni l'adressage ni
# le pare-feu. Seul le disque est zonal, d'où la garde dans `apply()`.
ZONE = "europe-west9-c"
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
#
# Depuis le 2026-09-11 l'instance tourne en `c3-standard-4` (4 vCPU, 16 Go) :
# c'est le seul gabarit que la région avait à offrir ce jour-là. Le défaut reste
# la mesure ; `--machine-type` porte le choix du jour. Un gabarit se change à
# froid sur l'instance existante, sans passer par ce script.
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
    # Un SEUL motif, sans `|` : `gsutil` est resolu vers `gsutil.CMD`, donc
    # lance par cmd.exe, qui lirait chaque `|` comme un tube. Les `.pyc` de
    # Python 3 vivent dans `__pycache__`, ce motif les couvre.
    r".*__pycache__.*",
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


def checks():
    """La table des vérifications, évaluée à l'APPEL et non à l'import : elle
    lit `ZONE`, que `configure()` peut avoir changé entre-temps. En dict de
    module, `--check --zone=c` aurait regardé b sans le dire."""
    return {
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
    table = checks()
    missing = [label for label, cmd in table.items() if not exists(cmd)]
    print()
    for label in table:
        print(f"  {'MANQUANT' if label in missing else 'ok      '}  {label}")
    elsewhere = foreign_disk_zone(disk_zones(), ZONE)
    if elsewhere:
        print(
            f"\n  ATTENTION  le disque {DISK} existe en {elsewhere}, pas en {ZONE} :"
            " `--apply` refusera. Voir la docstring pour le snapshot."
        )
    return 1 if missing else 0


def configure(zone=None, machine_type=None):
    """Applique les choix de la ligne de commande aux constantes du module.

    Réassigner des globales n'est pas élégant, mais c'est ce qui laisse toutes
    les fonctions de commande inchangées : elles lisent `ZONE` et
    `MACHINE_TYPE` au moment où elles construisent leur commande.
    """
    global ZONE, MACHINE_TYPE
    if zone:
        ZONE = zone
    if machine_type:
        MACHINE_TYPE = machine_type


def disk_zones():
    """Zones où un disque de ce nom existe déjà, dans tout le projet.

    `strip()` sur chaque ligne : sous Windows, `--format=value` finit par un
    retour chariot, et « europe-west9-b\\r » ne serait jamais égal à la cible.
    """
    result = run(
        [
            "gcloud",
            "compute",
            "disks",
            "list",
            f"--filter=name={DISK}",
            "--format=value(zone.basename())",
            f"--project={PROJECT_ID}",
        ],
        check=False,
    )
    return [line.strip() for line in (result.stdout or "").splitlines() if line.strip()]


def foreign_disk_zone(found_zones, target_zone):
    """La zone d'un disque existant AILLEURS que la cible, ou None.

    Fonction pure : la table de test est la spécification. Aucun disque =
    première installation, rien à protéger. Disque présent dans la cible = rien
    à refuser non plus, même s'il en reste un ailleurs : c'est l'état normal
    d'un déménagement, où l'ancien disque est gardé jusqu'à preuve que la
    nouvelle VM fonctionne.
    """
    if target_zone in found_zones:
        return None
    for zone in found_zones:
        if zone != target_zone:
            return zone
    return None


def guard_disk_zone():
    """Refuse de créer quoi que ce soit dans une zone où la bibliothèque n'est pas.

    Doit passer AVANT la première création : une fois le pare-feu ou un disque
    vide créés, le mal est fait. Changer de zone se fait par snapshot, jamais
    par ce script — il ne supprime rien, et déplacer un disque, c'est
    supprimer l'ancien.
    """
    elsewhere = foreign_disk_zone(disk_zones(), ZONE)
    if elsewhere is None:
        return
    snapshot = f"{DISK}-move"
    print(
        f"REFUS : le disque {DISK} existe en {elsewhere}, pas en {ZONE}.\n"
        "Le créer ici donnerait une bibliothèque VIDE. Pour déplacer la zone,\n"
        "dans cet ordre (snapshot d'abord, ancien disque supprimé en dernier) :\n"
        f"  gcloud compute disks snapshot {DISK} --zone={elsewhere} "
        f"--snapshot-names={snapshot} --project={PROJECT_ID}\n"
        f"  gcloud compute instances delete {INSTANCE} --zone={elsewhere} --project={PROJECT_ID}\n"
        "      (libère l'IP interne statique ; le disque survit, auto-delete=no)\n"
        f"  gcloud compute disks create {DISK} --zone={ZONE} "
        f"--source-snapshot={snapshot} --type=pd-balanced --project={PROJECT_ID}\n"
        f"  deploy_suwayomi.py --apply --zone={ZONE}\n"
        "  puis mettre à jour SUWAYOMI_GCE_ZONE sur animetix-web (rappel n° 3),\n"
        "  vérifier que la VM sert (scripts/verify/verify_suwayomi.py --status),\n"
        f"  et seulement alors : gcloud compute disks delete {DISK} --zone={elsewhere} "
        f"--project={PROJECT_ID}",
        file=sys.stderr,
    )
    sys.exit(2)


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
    guard_disk_zone()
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
    parser.add_argument("--zone", default=None, help=f"défaut : {ZONE}")
    parser.add_argument("--machine-type", default=None, help=f"défaut : {MACHINE_TYPE}")
    args = parser.parse_args()
    configure(zone=args.zone, machine_type=args.machine_type)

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
