# Runbook — rallumer la prod après une coupure de facturation GCP

## Ce qui s'est passé

Coupure **volontaire** de la facturation du projet GCP `animetix` (économie de
frais). Effets constatés le 2026-08-11 :

| Constat | Détail |
| --- | --- |
| Dernière requête servie | `2026-08-03 11:34 UTC` |
| Première erreur | `2026-08-03 11:57 UTC` — `The request failed because billing is disabled for this project.` |
| `animetix.xyz` | **503** sur toutes les pages (y compris l'URL Cloud Run directe) |
| `animetix-db` (Cloud SQL) | **SUSPENDED** |
| Sauvegardes Cloud SQL | **désactivées**, et **zéro sauvegarde existante** |
| `/ads.txt`, `/robots.txt` | **200** — servis par le Worker Cloudflare, indépendants de GCP |

Deux pièges vérifiés pendant le diagnostic :

- **`gcloud run services describe` ment.** Le service affiche `Ready: True`,
  révision `animetix-web-00058-864` à 100 % du trafic, alors que rien n'est
  servi. La cause n'apparaît que dans les logs :
  `gcloud logging read 'resource.type="cloud_run_revision" AND resource.labels.service_name="animetix-web"' --limit=5 --freshness=1d --project=animetix`
- **Ce n'est pas le coupe-circuit budgétaire du dépôt.** Le webhook
  `billing_alert_webhook` ([`backend/api/animetix/views/billing.py`](../backend/api/animetix/views/billing.py))
  ne fait que scaler `animetix-brain` à zéro ; il ne touche jamais à la
  facturation. Inutile de le chercher comme responsable.

> **Fenêtre de risque.** Google finit par supprimer les ressources d'un projet
> dont la facturation reste coupée (de l'ordre du mois). La base de production
> est suspendue **sans aucune sauvegarde**, et on ne peut pas l'exporter tant
> qu'elle est suspendue : le seul moyen de sécuriser les données est de
> rétablir la facturation, puis de sauvegarder immédiatement (étape 2).

## Ce que le rallumage va coûter

Relevé le 2026-08-11. Les montants sont des ordres de grandeur, pas un devis.

| Ressource | Facturation | Au repos |
| --- | --- | --- |
| **Cloud SQL `animetix-db`** (`db-f1-micro`, POSTGRES_15) | 24/7, indépendante du trafic | **~10 €/mois** — le seul vrai coût fixe |
| Cloud Run `animetix-web` (2 vCPU / 4 Gi, maxScale 3) | aucun `minScale` → scale-to-zero | ~0 |
| Cloud Run `animetix-brain` (L4 GPU, 4 vCPU / 16 Gi, maxScale 3) | aucun `minScale` → scale-to-zero | ~0 au repos, mais cher à la seconde dès qu'il sert |
| Connecteur VPC | **déjà supprimé** (la liste est vide) | 0 — l'économie du 2026-07-22 est acquise |
| GCS — 6 buckets, 10,7 GiB au total | stockage | ~0,25 €/mois |
| Memorystore Redis | non vérifiable (API bloquée par la coupure) | migré vers Upstash le 2026-07-22 — **à reconfirmer au rallumage** |
| Artifact Registry | non vérifiable (API bloquée par la coupure) | **à reconfirmer au rallumage** |

Autrement dit : **rallumer coûte de l'ordre de 10 €/mois au repos**, dominé par
Cloud SQL. Les deux services Cloud Run ne coûtent rien tant qu'ils ne servent
pas, y compris celui à GPU.

Ménage possible pendant qu'on y est : `gs://animetix_cloudbuild` pèse **10,6 GiB**
de déchets de build (les 5 autres buckets réunis font 0,11 GiB). Une règle de
cycle de vie à 30 jours suffit.

## Procédure

### 1. Rétablir la facturation

**Le compte de facturation lui-même est FERMÉ**, ce n'est pas un simple délien :

```
$ gcloud billing accounts list
ACCOUNT_ID            NAME                       OPEN
0117E7-19E331-1B0438  Mon compte de facturation  False    <-- fermé

$ gcloud billing projects describe animetix
billingAccountName: billingAccounts/0117E7-19E331-1B0438  <-- le projet y est
billingEnabled: false                                     --  toujours rattaché
```

Le projet est donc **déjà rattaché** au bon compte : il n'y a rien à ré-associer,
il faut **rouvrir le compte**. Une fois rouvert, la facturation du projet
repart seule.

Console → <https://console.cloud.google.com/billing/0117E7-19E331-1B0438> →
**Gestion du compte** → **Rouvrir le compte**. Un moyen de paiement valide est
exigé (la carte enregistrée est souvent à ressaisir après une fermeture).
`missaw.redfox@gmail.com` est `roles/billing.admin` sur ce compte, donc a bien
le droit de le faire.

La réouverture est **console uniquement** : `gcloud billing` sait lier, délier et
lire un compte, mais pas en rouvrir un.

Si Google refuse la réouverture (fermeture trop ancienne), créer un nouveau
compte de facturation puis rattacher le projet — ça, c'est faisable en CLI :

```bash
gcloud billing projects link animetix --billing-account=<NOUVEL_ID>
```

Vérification, dans les deux cas :

```bash
gcloud billing projects describe animetix   # attendu : billingEnabled: true
```

Compter quelques minutes de propagation avant que les API redeviennent
utilisables.

> Note : `gcloud billing` renvoyait initialement `PERMISSION_DENIED` parce que
> l'API `cloudbilling` n'était pas activée sur le projet. Elle l'est désormais
> (`gcloud services enable cloudbilling.googleapis.com --project=animetix`), ce
> qui rend les commandes ci-dessus utilisables **même facturation coupée**.

### 2. Sauvegarder la base — avant toute autre chose

Cloud SQL sort de `SUSPENDED` tout seul une fois la facturation rétablie. Dès
que `state` vaut `RUNNABLE` :

```bash
# Sauvegarde immédiate (l'instance n'en a aucune aujourd'hui)
gcloud sql backups create --instance=animetix-db --project=animetix

# Puis activer les sauvegardes automatiques + la restauration dans le temps
gcloud sql instances patch animetix-db --project=animetix \
    --backup-start-time=03:00 \
    --retained-backups-count=7 \
    --enable-point-in-time-recovery
```

Si l'instance reste `SUSPENDED` au-delà de quelques minutes :

```bash
gcloud sql instances patch animetix-db --project=animetix --activation-policy=ALWAYS
```

### 3. Vérifier que la prod est réellement revenue

```bash
python scripts/verify/verify_prod_after_billing.py
```

Le script contrôle, dans l'ordre : Cloud SQL hors `SUSPENDED`, sauvegardes
activées, `/fr/`, `/robots.txt`, `/sitemap.xml` en 200, présence du snippet
`adsbygoogle`, et **cohérence de l'ID éditeur entre la page et `/ads.txt`**.
Il sort en code 1 tant qu'un contrôle échoue.

Ne pas redéployer pour « réparer » : la prod tourne sur l'image
`web:1b0845bc78cbd9cd77845abc9ef88fb54d5adcdf`, et le déploiement est par
ailleurs bloqué par le budget LFS du compte GitHub. La coupure n'est pas un
problème de code.

### 4. Seulement ensuite, relancer AdSense

Le site est en « En préparation » avec `ads.txt` **Introuvable** depuis le
1er août. Le fichier est pourtant correct et servi en 200 par le Worker
Cloudflare depuis le 2026-07-05 (commit `07eb5d6a`) — c'est le domaine en 5xx
qui fait échouer le crawl.

1. `verify_prod_after_billing.py` doit d'abord être **entièrement vert**.
2. Vérifier que `pub-7900304271811221` est bien l'ID éditeur du compte
   (AdSense → Compte → Informations sur le compte). Le script compare déjà
   l'ID de la page à celui de `ads.txt`, mais ni l'un ni l'autre ne prouve
   qu'il s'agit du bon compte.
3. Demander la re-vérification du site dans la console AdSense.

## Points annexes relevés

- **`www.animetix.xyz` n'a aucun enregistrement DNS**, alors que le commit
  `7883f81f` a ajouté une route Worker pour ce sous-domaine. Sans effet tant que
  le site AdSense est déclaré en apex, mais la route est morte.
- Pour modifier `ads.txt` ou `robots.txt`, il faut **redéployer le Worker**
  (`scripts/deploy/cloudflare/animetix-proxy/`) : un déploiement web classique
  ne les touche pas, ils sont servis à l'edge.
