---
domaine: infra-gcp-deploiement
statut: cassé
maj: 2026-08-11
---

# Infrastructure GCP et déploiement

## En une phrase

Le site tourne sur Google Cloud en deux services indépendants — un serveur web sans GPU et un
service d'inférence sur carte graphique — et rien n'y arrive automatiquement : chaque mise en
production est une commande tapée à la main.

## Pourquoi c'est comme ça

**Deux services séparés, deux régions.** `animetix-web` sert Django et le frontend en
`europe-west9` ([`ci.yml:399-402`](../../.github/workflows/ci.yml)) ; `animetix-brain` sert
l'inférence sur NVIDIA L4, 4 vCPU / 16 Gio, en `europe-west1`
([`deployments.yaml:9-28`](../../deploy/deployments.yaml),
[`ci.yml:516-519`](../../.github/workflows/ci.yml)). Attention : `deployments.yaml` **ne décrit pas
le service web** — il ne contient que `brain` et `jobs`. Le gabarit du web (2 vCPU / 4 Gio,
`maxScale 3`) n'est relevé nulle part dans le dépôt ; la seule trace écrite est le relevé du
2026-08-11 dans
[RUNBOOK_BILLING_RESTORE.md:41](../../docs/RUNBOOK_BILLING_RESTORE.md), pris depuis le service en
place. La séparation n'est pas esthétique : les
poids des modèles ne rentrent pas dans les 4 Gio du web, et un GPU allumé en permanence pour
servir des pages HTML coûterait un ordre de grandeur de plus.

**Le déploiement est manuel par décision explicite.** Le commentaire en tête du workflow le dit :
« *Prod-only pipeline. On push/PR to main it runs the checks only.* »
([`ci.yml:4-6`](../../.github/workflows/ci.yml)). Voir « Ce qui marche vraiment » pour la garde
exacte et la commande.

**Le déploiement se fait en deux temps.** La nouvelle révision démarre **sans trafic**, accessible
seulement par une URL taguée `candidate` ; elle ne prend le trafic qu'après un test de fumée réussi
sur `/healthz/` ([`ci.yml:437-493`](../../.github/workflows/ci.yml)). Une révision qui démarre mais
échoue au runtime — migration cassée, secret manquant — ne sert donc jamais un seul utilisateur, et
il n'y a rien à annuler.

**Git LFS a été abandonné pour le déploiement.** Le checkout `lfs: true` épuisait le budget de
bande passante LFS du compte GitHub et bloquait **tous** les déploiements dès la première étape.
Les assets lourds vivent désormais dans `gs://animetix-deploy-assets` et sont injectés dans le
contexte de build par une première étape Cloud Build
([`cloudbuild.yaml:39-70`](../../cloudbuild.yaml)). Le raisonnement complet est dans
[DEPLOY_LFS_TO_GCS.md](../../docs/DEPLOY_LFS_TO_GCS.md).

**Le domaine passe par un Worker Cloudflare**, pas par un mapping Cloud Run
([`scripts/deploy/cloudflare/animetix-proxy/`](../../scripts/deploy/cloudflare/animetix-proxy/)).
Conséquence majeure, voir « Pièges ».

## Où ça vit

- [`.github/workflows/ci.yml`](../../.github/workflows/ci.yml) — les vérifications **et** les deux
  jobs de déploiement. C'est le fichier qui fait autorité sur « comment ça part en prod ».
- [`cloudbuild.yaml`](../../cloudbuild.yaml) — la construction des trois images (web, brain,
  dataflow), sélectionnable par `_BUILD_TARGET`.
- [`deploy/deployments.yaml`](../../deploy/deployments.yaml) — le manifeste : service GPU, jobs
  Cloud Run, plannings, buckets, CDN, Worker.
- [`scripts/deploy/gcp/deploy_jobs.py`](../../scripts/deploy/gcp/deploy_jobs.py) — crée les jobs
  Cloud Run et leurs déclencheurs Cloud Scheduler à partir du manifeste.
- [`scripts/deploy/gcp/deploy_brain.py`](../../scripts/deploy/gcp/deploy_brain.py) — le chemin
  alternatif, à la main, pour le service GPU.
- [`deploy/Dockerfile`](../../deploy/Dockerfile) et
  [`deploy/Dockerfile.brain`](../../deploy/Dockerfile.brain) — ce que chaque image contient.
- [`docs/RUNBOOK_BILLING_RESTORE.md`](../../docs/RUNBOOK_BILLING_RESTORE.md) — la procédure de
  rallumage, et l'état constaté le 2026-08-11.

Cartes : [[index]] pour la structure d'ensemble, [[backend-adapters-inference]] pour le code que
l'image GPU exécute (`brain_service.py`).

## Ce qui marche vraiment

### Comment la production se déploie — et ce qu'un `push` fait vraiment

**Un `git push` ne déploie jamais la production GCP.** Les deux jobs de déploiement portent la même
garde :

- `deploy-to-prod` : `github.event_name == 'workflow_dispatch' && github.ref == 'refs/heads/main'
  && inputs.deploy_to_prod && success()` ([`ci.yml:389`](../../.github/workflows/ci.yml)) ;
- `deploy-brain-to-prod` : **retiré le 2026-10-02**. Il construisait
  `deploy/Dockerfile.brain`, sans `SERVES_TEXT`, et `verify_text_serving.py`
  l'arrêtait donc à chaque déclenchement ; le brain se construit à la main
  (`cloudbuild.brain-code.yaml` / `cloudbuild.brain-baked.yaml`).

Sur un `push` ou une pull request vers `main`, `github.event_name` ne vaut jamais
`workflow_dispatch` : seules les vérifications tournent. Une CI verte sur `main` ne dit **rien** de
ce que la production sert.

La commande qui déploie, elle, est celle-ci — cochage explicite d'une case, depuis `main` :

```bash
gh workflow run ci.yml -f deploy_to_prod=true --ref main
```

Elle est documentée dans [DEPLOY_LFS_TO_GCS.md](../../docs/DEPLOY_LFS_TO_GCS.md). Le job enchaîne
ensuite : Cloud Build avec `_BUILD_TARGET=web` et l'image taguée par le SHA du commit
([`ci.yml:431-436`](../../.github/workflows/ci.yml)) → `gcloud run deploy --no-traffic --tag
candidate` → test de fumée sur `/healthz/` (30 tentatives espacées de 10 s) → `update-traffic
--to-latest`. Le brain n'a plus de bouton dans la CI (retiré le 2026-10-02).

**Chemin manuel, tant que GitHub Actions est bloqué par la facturation (depuis le 2026-09-09).**
Prouvé le 2026-09-13 et utilisé depuis : `gcloud builds submit --config cloudbuild.yaml
--substitutions=_TAG=<sha>,_BUILD_TARGET=web` (depuis PowerShell, substitutions entre
guillemets), puis `gcloud run deploy animetix-web --no-traffic --tag candidate`, test sur l'URL
`candidate---…`, puis `update-traffic`. **L'image se désigne par son digest**
(`…/web@sha256:<digest>`, lu par `gcloud artifacts docker images describe …/web:<sha>
--format='value(image_summary.digest)'`), jamais par la balise : juste après le push, Cloud Run
ne trouvait pas l'image par sa balise et la révision échouait (00110-tasks, 2026-09-24). Même
règle pour le brain, dont le manifeste de référence
([`deploy/run/animetix-brain.service.yaml`](../../deploy/run/animetix-brain.service.yaml)) décrit
les étapes.

**Depuis le 2026-09-11, plus rien ne part sur `push`.**
[`deploy_to_hf.yml`](../../.github/workflows/deploy_to_hf.yml) se déclenchait sur `push: branches:
[main]` filtré par chemins (`backend/**`, `frontend/**`, `requirements*.txt`, `deploy/**`) et
poussait un miroir du code sur des Spaces Hugging Face. Ce déclencheur a été retiré le même jour
que celui de `ci.yml` : le miroir est maintenant `workflow_dispatch` seul, à lancer après un
déploiement prod réussi. Le paragraphe qui suit décrit l'époque où il partait encore sur `push`.

Vérifié — et le relevé est plus intéressant que prévu.
`gh run list --workflow=deploy_to_hf.yml --limit 20 --json conclusion,createdAt` rend **20 runs :
8 `success` et 12 `failure`**, et la coupure est nette dans le temps. Les 8 verts vont du
2026-08-01 au 2026-08-10 ; les 12 rouges sont tous du 2026-07-30 ou avant, dont dix d'affilée le
seul 30 juillet. Le miroir était donc **cassé jusqu'au 2026-08-01**, puis réparé — un `push` le
déploie bel et bien aujourd'hui. Ne pas lire le taux d'échec brut (12/20) comme un service
instable : c'est une panne datée et résolue, pas un aléa.

Donc « pousser ne déploie rien » est vrai pour GCP et **faux** en général.

**Les jobs planifiés ne sont pas déployés par la CI.** Aucun fichier de `.github/` ne mentionne
`deploy_jobs.py` (`grep -rn "deploy_jobs" .github/` : aucun résultat ; `deploy_brain` y apparaissait
trois fois — `ci.yml:17`, `:503`, `:508` — toutes pour la même case à cocher du workflow,
retirée le 2026-10-02, jamais le script). Les jobs Cloud Run et leurs
déclencheurs Cloud Scheduler viennent d'une exécution manuelle de
[`scripts/deploy/gcp/deploy_jobs.py`](../../scripts/deploy/gcp/deploy_jobs.py), qui lit
[`deploy/deployments.yaml`](../../deploy/deployments.yaml).

Conséquence directe et coûteuse : **modifier `deployments.yaml` ne change rien en production.** Les
correctifs de coût GPU du 2026-08-11 — déplanification de `animetix-data-ingestion`, passage de
`animetix-health-monitoring` d'horaire à quotidien — sont committés et **inertes** tant que le
script n'est pas rejoué. **Non vérifié :** s'il l'a été depuis ; la facturation coupée empêche
d'interroger Cloud Scheduler.

**Le brain n'a jamais été déployé avec succès depuis la CI.** Vérifié de façon exhaustive, pas sur
un échantillon : `gh run list --workflow=ci.yml --event=workflow_dispatch --limit 100` rend
**47 déclenchements manuels**, chacun inspecté par `gh run view <id> --json jobs`. Sur les 47,
**35 ne contiennent pas le job** (ils sont antérieurs à sa création) ; sur les **12** qui le
contiennent, `Deploy Brain to Production` est **10 fois `skipped`, 1 fois `failure`** (run
`30611630223`, 2026-07-31) **et 1 fois `cancelled`** (run `30718267408`, 2026-08-01, après
2 h 28). **Zéro `success`.**

Le déploiement web, lui, a réussi trois fois sur la fenêtre récente (les 8 derniers
déclenchements) : runs `29442900708` (2026-07-15), `30692743025` et `30694943451` (tous deux le
2026-08-01). Ce chiffre-là est bien un échantillon, pas un total — sur les 47 runs, `Deploy to
Production` a réussi plus souvent.

### L'état réel de la production, aujourd'hui

**Elle ne sert rien.** Depuis le 2026-08-03 11:57 UTC, toutes les requêtes renvoient 503 « *The
request failed because billing is disabled for this project* », y compris sur l'URL Cloud Run
directe. La dernière requête servie date du 2026-08-03 11:34 UTC. `animetix-db` (Cloud SQL) est
`SUSPENDED`, ses sauvegardes sont désactivées et **il n'en existe aucune**. Le compte de
facturation lui-même est **fermé** (`OPEN: False`), pas simplement délié du projet — sa réouverture
passe par la console, `gcloud billing` ne sait pas le faire. Tout ceci est relevé dans
[RUNBOOK_BILLING_RESTORE.md](../../docs/RUNBOOK_BILLING_RESTORE.md).

**La production tourne sur du code du 1er août.** L'image servie est
`web:1b0845bc78cbd9cd77845abc9ef88fb54d5adcdf` (runbook, §3) ; ce commit date du 2026-08-01
(`git log -1 --format=%ad --date=short 1b0845bc`). Au 2026-08-11 — la date de `maj:` de cette note
— le dépôt avait **plus de 400 commits d'avance** sur ce que la prod a servi en dernier. Le compte
exact bouge à chaque commit ; le recalculer plutôt que de croire ce chiffre :

```bash
git rev-list --count 1b0845bc..HEAD
```

**Ce qui répondait quand même pendant la panne** : `/ads.txt` et `/robots.txt`, en 200 — ils sont
servis par le Worker Cloudflare, qui ne dépend d'aucune ressource GCP (runbook, tableau §1).

### La contradiction de COST_AUDIT.md — verdict

[COST_AUDIT.md](../../docs/COST_AUDIT.md) affirme, dans sa note d'audit du 2026-06-22
(lignes 49-51), que « *Cloud Run's default `minInstances=0` means the GPU **already scales to
zero → $0 when idle*** » et que le coût GPU est « *load-driven, not a permanent floor* ». Sa
section 4.1 (ligne 84) répète la même chose.

**COST_AUDIT.md est la source fausse.** Pas sur le fait technique — `min_instances: 0` est bien
dans le manifeste ([`deployments.yaml:26`](../../deploy/deployments.yaml)) — mais sur la conclusion,
parce qu'elle confond *aucune charge utilisateur* et *au repos*. Le dépôt réveillait lui-même le
GPU, en continu, pour zéro utilisateur. **Trois déclencheurs et un multiplicateur**, tous lisibles
dans le code :

1. **La sonde de vivacité envoyait une vraie génération.** `animetix-health-monitoring` tournait
   **toutes les heures** et exécute `monitor_inference_health()`, qui fait un
   `POST /generate` sur le brain — pas un ping HTTP
   ([`rlhf_pipeline.py:24-47`](../../backend/pipeline/mlops/rlhf_pipeline.py),
   [`deployments.yaml:100-114`](../../deploy/deployments.yaml)). Soit 24 réveils de L4 par jour,
   ~2,2 h de GPU quotidiennes pour vérifier que le service est vivant.
2. **Construire le moteur d'inférence suffisait à réveiller le GPU.**
   `FallbackInferenceAdapter.__init__` sondait la santé de **tous** ses adaptateurs, dont le brain :
   n'importe quel job planifié qui instanciait le moteur allumait un L4 sans faire la moindre
   inférence ([`fallback_adapter.py:64-69`](../../backend/adapters/inference/fallback_adapter.py),
   qui conserve le commentaire expliquant pourquoi il ne faut pas le remettre).
3. **Un job nocturne brûlait ~4 h de GPU par nuit en ne produisant rien.**
   `animetix-data-ingestion` échouait sur un `FileNotFoundError` avalé ~50 s après le démarrage,
   puis tournait jusqu'au timeout d'une heure, avec 3 relances Cloud Run — soit 4 tentatives par
   nuit, ~110 $/mois ([`deployments.yaml:66-86`](../../deploy/deployments.yaml)).

Et le multiplicateur, qui rend chacun des trois beaucoup plus cher qu'il n'en a l'air :
**`/health` est servi par le service GPU lui-même**, sans clé d'API
([`brain_service.py:327-330`](../../backend/adapters/inference/brain_service.py)), et le conteneur
charge **deux modèles** avant même de lancer uvicorn
([`Dockerfile.brain:242`](../../deploy/Dockerfile.brain)). Une sonde qui « ne fait que vérifier la
santé » paie donc un démarrage complet — c'est ce qui transforme le mécanisme 2 en dépense réelle.

Ce n'est pas un déclencheur **périodique** pour autant. `grep -rn "/health" backend/` rend
**5 lignes dans 4 fichiers** ; trois concernent le `/health` du brain, et aucune n'est appelée sur
une cadence :

- [`brain_api_adapter.py:575`](../../backend/adapters/inference/brain_api_adapter.py) — la sonde de
  la chaîne d'inférence. C'est elle le vrai moteur de la dépense, via le mécanisme 2.
- [`brain_service.py:327`](../../backend/adapters/inference/brain_service.py) — la définition de la
  route, côté serveur.
- [`compare_models_wandb.py:204-212`](../../backend/pipeline/evaluation/compare_models_wandb.py) —
  un appelant extérieur bien réel : il compose `BRAIN_URL + "/health"` et fait un `GET` avec un
  en-tête `X-API-Key`. Mais c'est un outil d'évaluation lancé à la main (`if __name__ ==
  "__main__"`). Et
  `grep -rn compare_models_wandb --include=*.py --include=*.yaml --include=*.yml .` rend **une
  seule ligne** — `compare_models_wandb.py:154`, une chaîne de message de log dans le fichier
  lui-même : personne ne l'importe, aucun manifeste ne le planifie. Il réveille donc le GPU quand
  on l'exécute, pas sur un rythme, et n'entre pas dans le calcul du coût récurrent. Il compte pour
  **deux** des cinq lignes du grep précédent (`:207` et `:208`).

La cinquième ligne, `alert_service.py:79`, ne concerne pas ce service : c'est un
`link="/admin/health"`, une route d'administration du service **web**, sans rapport avec le brain.
Elle est nommée ici pour que le lecteur qui lance la commande retrouve son compte.

La mesure est datée et sourcée : commit `2bcda453` (2026-08-11), relevé dans les logs Cloud Run des
30 juillet et 2 août — **~35 démarrages d'instance GPU par jour** sur `animetix-brain`, ~5 min 30
facturées chacune, « *pour un service qui ne sert quasiment aucun utilisateur* ». Cela fait environ
3 h 15 de L4 par jour rien qu'en réveils, auxquelles s'ajoutent les ~4 h du batch nocturne.

Autrement dit : la ligne « $0 idle » décrit une propriété de la **ressource**, pas une propriété du
**système**. Le système ne s'est jamais reposé. Depuis les correctifs du 2026-08-11 la conclusion de
COST_AUDIT peut redevenir vraie — mais seulement une fois `deploy_jobs.py` rejoué, et le batch
nocturne lui-même reste à traiter (le commit `2bcda453` le dit explicitement : « *Reste ouvert : le
batch nocturne lui-meme occupe le GPU ~4 h chaque nuit* »).

### Ce que ça coûte vraiment au repos

Relevé du 2026-08-11 dans [RUNBOOK_BILLING_RESTORE.md](../../docs/RUNBOOK_BILLING_RESTORE.md) (§2) :

- **Cloud SQL `animetix-db`** (`db-f1-micro`, POSTGRES_15), facturée 24/7 : **~10 €/mois**. C'est le
  seul vrai coût fixe.
- Les deux services Cloud Run, sans `minScale` : ~0 au repos — sous réserve du point précédent.
- **Connecteur VPC : déjà supprimé**, la liste est vide. L'économie du 2026-07-22 est acquise.
- 6 buckets GCS, 10,7 Gio au total, ~0,25 €/mois — dont **10,6 Gio de déchets de build** dans
  `gs://animetix_cloudbuild`, que les cinq autres buckets réunis (0,11 Gio) ne pèsent pas.
- **Memorystore Redis : migré vers Upstash le 2026-07-22**, donc a priori plus facturé par GCP —
  mais le runbook lui-même marque cette ligne « à reconfirmer au rallumage », l'API étant bloquée
  par la coupure. Artifact Registry : non vérifiable pour la même raison.

À comparer avec le tableau de [COST_AUDIT.md](../../docs/COST_AUDIT.md) §2, qui annonce « Databases
$80-200 », « Vector Store $30-60 » et « Cloud Storage $15-50 » : un ordre de grandeur au-dessus du
relevé, et le vector store n'est pas une ressource distincte — c'est l'extension `pgvector` de la
même instance Cloud SQL déjà comptée. Ce tableau est une estimation a priori, jamais confrontée à
une facture.

## Pièges

**`gcloud run services describe` ment.** Pendant toute la panne, le service affichait `Ready: True`
et une révision à 100 % du trafic alors que rien n'était servi. La cause n'apparaît que dans les
logs (`gcloud logging read 'resource.type="cloud_run_revision" AND
resource.labels.service_name="animetix-web"'`). Ne jamais conclure « la prod est debout » depuis un
`describe` — c'est une demi-journée perdue à chercher un bug de code qui n'existe pas.

**Éditer `deployments.yaml` ne déploie rien.** Le fichier est un manifeste lu par un script lancé à
la main. Un commit qui « corrige un planning » ne corrige rien tant que
`python scripts/deploy/gcp/deploy_jobs.py` n'a pas tourné.

**Un déploiement web ne touche ni `ads.txt` ni `robots.txt`.** Ils sont servis à l'edge par le
Worker Cloudflare et exigent un déploiement séparé depuis
[`scripts/deploy/cloudflare/animetix-proxy/`](../../scripts/deploy/cloudflare/animetix-proxy/)
(runbook, « Points annexes »).

**Modifier `data/processed` ou `data/artifacts` sans resynchroniser le bucket déploie l'ancienne
donnée.** L'étape `hydrate-web-assets` fait un `gsutil rsync -r -d` depuis
`gs://animetix-deploy-assets` **par-dessus** le contexte de build
([`cloudbuild.yaml:53-67`](../../cloudbuild.yaml)) : le bucket fait autorité, pas le dépôt, et le
`-d` supprime ce qui n'est pas dans le bucket. Il faut lancer
`scripts/deploy/gcp/sync_web_assets_to_gcs.sh` **avant** le déploiement.

**Ne pas construire `_BUILD_TARGET=all` depuis la CI.** Le build brain + dataflow dépasse le
timeout d'étape Cloud Build, et un build de plus d'une heure survit au jeton Workload Identity, dont
le rafraîchissement échoue ensuite : `all` ne se termine jamais
([`ci.yml:424-430`](../../.github/workflows/ci.yml)).

**La base de production n'a aucune sauvegarde**, et une instance `SUSPENDED` ne peut pas être
exportée. Le seul ordre possible est : rétablir la facturation, puis sauvegarder immédiatement —
pas l'inverse (runbook, encadré « Fenêtre de risque » et §2).

**Le compte de facturation est fermé, pas délié.** Chercher à le rattacher au projet est une fausse
piste : le projet y est déjà rattaché, c'est le compte qu'il faut rouvrir, et seule la console sait
le faire. Détails d'accès et identifiants dans [[ops/facturation-gcp]].

**Le coupe-circuit budgétaire du dépôt n'est pas responsable de la coupure.** Le webhook
[`billing.py`](../../backend/api/animetix/views/billing.py) ne fait que descendre `animetix-brain`
à zéro instance ; il ne touche jamais la facturation. Vérifié pendant le diagnostic du 2026-08-11.

## Voir aussi

- [RUNBOOK_BILLING_RESTORE.md](../../docs/RUNBOOK_BILLING_RESTORE.md) — la procédure de rallumage,
  dans l'ordre. À lire avant toute action sur GCP.
- [DEPLOY_LFS_TO_GCS.md](../../docs/DEPLOY_LFS_TO_GCS.md) — pourquoi le déploiement ne touche plus
  Git LFS, et la commande de resynchronisation des assets.
- [COST_AUDIT.md](../../docs/COST_AUDIT.md) — **à lire avec la section « Ce qui marche vraiment »
  ci-dessus.** Ses notes d'audit §2 et §4.1 sur le coût GPU sont fausses, et son tableau de coûts
  fixes est une estimation a priori.
- [ARCHITECTURE.md](../../docs/ARCHITECTURE.md) — la vue d'ensemble annoncée du système.
- [Design : mode maintenance](../../docs/specs/2026-07-10-maintenance-mode-design.md) — un drapeau
  en base, basculable depuis l'admin Django. Le choix est motivé par une contrainte de ce domaine,
  citée dans la spec elle-même : « *effet immédiat, aucun redéploiement — contrainte : les
  env-updates Cloud Run réutilisent l'ancienne image* ».
- [[inference]] — ce que le service GPU sert, et pourquoi son `/health` ne prouve pas ce qu'on croit.
- [[ops/facturation-gcp]] — comptes, identifiants et accès (local, non publié).
