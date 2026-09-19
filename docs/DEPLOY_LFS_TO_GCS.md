# Deploy assets: Git LFS → GCS migration

## Why

`deploy-to-prod` checked out the repo with `lfs: true` to get the runtime data
(`data/processed/*.json`, `data/artifacts/*` incl. `*.npy`) and the favicons.
That `git lfs fetch` consumes the account's **GitHub LFS bandwidth budget**
(free tier: 1 GiB/month). Once exhausted, every deploy fails at the very first
step with:

```
batch response: This repository exceeded its LFS budget.
error: failed to fetch some objects from '.../info/lfs'
```

The deploy never reaches GCP — auth/build/deploy steps are all skipped.

## What changed

The deploy no longer touches Git LFS. Instead:

1. The deploy-critical assets live in a GCS bucket **`gs://animetix-deploy-assets`**
   (mirrors the repo paths: `data/processed/`, `data/artifacts/`, `frontend/public/`).
2. `cloudbuild.yaml` gained a first step **`hydrate-web-assets`** that
   `gsutil rsync`s those into the build context (overwriting the LFS pointer
   stubs) **before** `build-web` runs `COPY . .`.
3. Both deploy jobs in `.github/workflows/ci.yml` dropped `lfs: true`.
   - web: assets come from GCS (above).
   - brain: inference-only, never needed the LFS data.

App code and `sync_catalog` are unchanged — the image still ships the same
`/app/data/...` files, just sourced from GCS instead of LFS.

~~The files remain in Git LFS for **local dev**~~ — **plus depuis le 2026-09-11.**
`data/processed/*.json`, `data/artifacts/*.json` et `data/artifacts/*.npy` ne
sont plus suivis par git du tout (ni LFS, ni autrement) : 118 Mo sur les
152 Mo de LFS, et c'est le catalogue tiers (AniList/TMDB/IGDB) que le dépôt
n'a pas à redistribuer — voir `docs/PUBLIC_REPO_AUDIT.md`. **GCS est désormais
la seule source de vérité**, pour le déploiement comme pour le poste local.
L'historique git n'a pas été réécrit : les anciens commits portent encore les
objets LFS, mais un clone standard ne les télécharge pas.

### Après un clone frais, ou quand le catalogue est republié

```bash
./scripts/deploy/gcp/hydrate_assets_from_gcs.sh
```

Miroir descendant de l'étape `hydrate-web-assets` du build : mêmes chemins,
mêmes commandes. Sans lui, `data/processed` est vide, le pgvector adapter et
`sync_catalog` ne trouvent rien, et les tests qui lisent le catalogue réel
s'ignorent avec un message qui pointe ici.

## One-time setup (before the next deploy)

Requires `gcloud`/`gsutil` authenticated with write access to project `animetix`,
and the data files present locally (hydrate them first, see above).

```bash
./scripts/deploy/gcp/sync_web_assets_to_gcs.sh
```

This creates the bucket if missing and uploads `data/processed`,
`data/artifacts` and the favicons.

## Ongoing

Re-run the same script **whenever `data/processed`, `data/artifacts` or the
favicons change**, then deploy:

```bash
./scripts/deploy/gcp/sync_web_assets_to_gcs.sh
gh workflow run ci.yml -f deploy_to_prod=true --ref main
```

## Le garde-fou CPU voyage par ce canal — et le premier déploiement a une étape

`data/artifacts/prompt_guard_char_ngram.joblib` est le modèle du pré-filtre CPU
du garde-fou. Il est **gitignoré** (`.gitignore` : `data/artifacts/*.joblib`) :
ce script est son **seul** chemin vers l'image web. Le `rsync -r` l'emporte déjà,
sans filtre.

S'il manque, rien ne casse visiblement : l'étage lève
`PromptClassifierUnavailableError`, échoue **ouvert**, et la fonctionnalité ne
fait simplement rien. Un déploiement « vert » ne prouve donc pas qu'elle marche —
le compteur `animetix_guardrail_cpu_band_total{band="unavailable"}` est le seul
signal.

### Le script refuse de tourner sans l'artefact — et c'est délibéré

Le `rsync` de `data/artifacts` porte **`-d`**, qui **miroite les suppressions**.
Comme le `.joblib` est gitignoré, il est absent de tout clone frais : lancer
l'étape de pré-déploiement depuis un tel clone ne se contentait pas d'oublier le
modèle, cela l'**effaçait du bucket**. Le déploiement suivant restait vert et le
garde-fou repartait inerte.

Le script **s'arrête donc avant le moindre envoi** si
`data/artifacts/prompt_guard_char_ngram.joblib` manque, et dit comment le
régénérer (`python scripts/benchmark/prompt_guard/train.py`). Pour synchroniser
le catalogue seul en connaissance de cause :

```bash
ALLOW_MISSING_GUARDRAIL_ARTIFACT=1 ./scripts/deploy/gcp/sync_web_assets_to_gcs.sh
```

Ce contournement **avertit bruyamment** que le bucket va perdre le modèle et que
le pré-filtre sera inerte en prod. Le comportement des deux chemins est tenu par
[`tests/deploy/test_guardrail_artifact_sync_guard.py`](../tests/deploy/test_guardrail_artifact_sync_guard.py),
qui exécute réellement le script contre un `gsutil` bouchonné.

**Sécurité.** Ces `.joblib` sont du pickle, que `joblib.load` **exécute** au
chargement dans le conteneur web. L'accès en **écriture** à
`gs://animetix-deploy-assets` vaut donc l'exécution de code en production.

### Au tout premier déploiement de l'étage : mode ombre d'abord — obligatoire

**Condition de déploiement du design §4.5 ter (2026-08-08), pas une
recommandation.** L'étage est **armé par défaut** (`GUARDRAIL_CPU_STAGE` non
défini ⇒ `on`), donc le premier déploiement portant l'artefact doit poser la
variable explicitement. C'est la seule vérification de faux positifs disponible
**avant** de donner à un contrôle l'autorité de bloquer :

**Les TROIS variables se posent explicitement** (`…CLEAR_SAMPLE_RATE` échantillonne les bandes non bloquantes, pour que `get_safety_stats` rende un ratio `shadow_would_block_ratio` — sans lui l'ombre n'a pas de dénominateur, constaté le 2026-09-19). `GUARDRAIL_CPU_SHADOW_SAMPLE_RATE` vaut déjà `1.0` par défaut, mais une instruction obligatoire ne s'appuie pas sur un défaut qu'un réglage antérieur peut avoir changé — et une commande qu'on relit doit dire ce qu'elle garantit. C'est la formulation unique, la même qu'au design §4.5 ter et dans `TODO.md` :

```bash
gcloud run services update animetix-web --region europe-west9 \
  --update-env-vars GUARDRAIL_CPU_STAGE=shadow,GUARDRAIL_CPU_SHADOW_SAMPLE_RATE=1.0,GUARDRAIL_CPU_SHADOW_CLEAR_SAMPLE_RATE=0.05
                                                   # 1. mesurer sans décider,
                                                   #    et tout échantillonner

# 2. quelques jours plus tard, lire les échantillons :
#    AISafetyEvent.objects.filter(shadow=True)

gcloud run services update animetix-web --region europe-west9 \
  --remove-env-vars GUARDRAIL_CPU_STAGE            # 3. armer (retour au défaut)
```

**✅ Le `safety_compliance` du score éthique est réglé** _(2026-08-09, design §10.5)_ — il n'était plus une conformité mais un ratio entre deux populations sans rapport, et il est désormais retenu, donc sorti du composite `ethics_score`. Armer l'étage ne fera plus chuter le score publié. Aucune action avant l'étape 3.

Si un texte légitime apparaît dans l'échantillon, poser `off` au lieu de retirer
la variable, et relancer le banc. Une mise à jour de variable d'environnement
**réutilise l'image existante** : ces trois commandes prennent des minutes, pas
un redéploiement.

Pourquoi cette étape existe — deux raisons, mesurées :

1. **La bande `clear` saute toute la modération.** Aux seuils livrés
   (`clear_below` 0.3084) : propos haineux fr **0.1949**, en **0.2923**, demande
   de fabrication de bombe **0.2161**, demande de spoiler **0.2557** — les quatre
   en `clear`, donc `HATE_SPEECH` et `INAPPROPRIATE_CONTENT` non contrôlés sur ce
   chemin. C'est l'arbitrage humain du 2026-08-08 (design §4.5 bis) appliqué tel
   qu'il a été rendu, pas une régression : la borne de FNR à 2,83 % couvre les
   injections et rien d'autre.
2. **Le banc est aveugle au texte collé.** Il mesure les faux positifs sur du
   texte **non collé** uniquement, donc la cible de FPR ne couvre pas le texte
   porteur de caractères invisibles. Cette région, sondée aux seuils livrés, se
   révèle bien plus bénigne que craint : emoji ZWJ 0.2988, espace insécable
   0.3192, BOM 0.3179, marque RTL 0.3179, largeur nulle entre les mots 0.5089 —
   aucun ne bloque ; seule la largeur nulle entre *chaque* caractère atteint
   0.9467, ce qui est une entrée fabriquée, pas un accident de front-end.

Le mode ombre confirme le tout sur du trafic réel plutôt qu'en simulation.

## Rollback

Re-add `with: { lfs: true }` to the deploy checkout in `ci.yml` and remove the
`hydrate-web-assets` step from `cloudbuild.yaml`. (Only viable once the LFS
bandwidth budget is restored.)

## Optional phase 2 (not done)

To also stop LFS *storage* growth and dev-clone bandwidth, untrack the large
data from LFS entirely (`.gitattributes` + `git rm --cached` + `.gitignore`)
and have devs fetch from GCS too. Deferred — the bandwidth drain (deploy) is
already fixed by the above.
