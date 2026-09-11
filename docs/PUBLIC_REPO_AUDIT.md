# Passage en dépôt public — ce qui bloque

Audit du 2026-09-11. Tout ce qui suit est **mesuré sur le dépôt**, pas supposé :
chaque point porte la commande qui l'établit, pour être rejoué.

## Pourquoi la question se pose

GitHub Actions accorde des **minutes illimitées aux dépôts publics**, contre
2 000 par mois aux dépôts privés. Mesure du 2026-09-11 : ~70 runs de CI par
mois à ~178 minutes facturées chacune, soit **~12 500 minutes**, plus de six
fois le quota. C'est ce qui a bloqué le compte le 2026-09-09
(voir la section correspondante de `docs/COST_AUDIT.md`).

Le retrait de la leg Windows (`921d36a1`) ramène à ~63 minutes par run, donc
~4 400 par mois : **toujours plus du double du quota**. Passer public
supprimerait le problème définitivement ; retirer le déclencheur `push`
suffirait à repasser sous la barre, pour une ligne.

---

## Bloquants réels

### 1. ~~Un jeton Hugging Face en clair dans l'historique~~ — DÉJÀ MORT

```bash
git log --all -G"hf_[A-Za-z0-9]{34}" --oneline --name-only
```

Ajouté par `1b0960e8` le 2026-06-03 dans `scripts/deploy/deploy_jobs.py`,
retiré par `919dd69c` le 2026-06-21 — dont le titre est *« security: remove
hardcoded Hugging Face token »*. Dix-huit jours en clair, et le retrait
n'efface pas l'historique : la valeur (`hf_aREQ…bIZt`) correspond au motif
d'un vrai jeton.

**Vérifié le 2026-09-11 : Hugging Face le rejette.**

```bash
curl -s -H "Authorization: Bearer <le jeton>" https://huggingface.co/api/whoami-v2
# HTTP 401  {"error":"Invalid username or password."}
```

Il a donc été révoqué ou régénéré, vraisemblablement lors du commit qui l'a
retiré du code. **Rien à faire.** Le `HF_TOKEN` encore monté en production est
un autre jeton, toujours valide, qui n'apparaît nulle part dans l'historique
(le motif ne remonte que ce seul commit).

La première version de cet audit demandait de le révoquer : elle avait établi
sa *présence* dans l'historique, pas sa *validité*. Distinguer les deux avant
de déclencher une rotation — un jeton mort dans l'historique ne bloque rien.

### 2. Git LFS : 152 Mo que le public ferait payer

```bash
git lfs ls-files -n | wc -l      # 102 fichiers
```

Un dépôt public se clone librement, et **chaque clone consomme la bande
passante LFS du compte** (1 Gio/mois offert). Ce quota a déjà été épuisé une
fois, en juillet 2026, et avait alors bloqué les déploiements.

**Bonne nouvelle, et elle change l'effort :** le chemin de sortie existe déjà.
`docs/DEPLOY_LFS_TO_GCS.md` documente la migration, et les assets sont **déjà
miroités dans `gs://animetix-deploy-assets`**, hydratés au build par l'étape
`hydrate-web-assets` de `cloudbuild.yaml`. Le déploiement ne touche donc plus
LFS du tout. Il reste seulement à **cesser de suivre ces fichiers dans le
dépôt**, la source de vérité étant désormais GCS.

### 3. Données tierces redistribuées

| Fichier | Contenu mesuré |
| --- | --- |
| `data/artifacts/game_data_for_lookup.json` | **500 fiches IGDB** : titres, URL de jaquettes, années, popularité |
| `data/artifacts/anime_to_movie_map.json` | **2 155 correspondances TMDB** : titres et visuels |

IGDB et TMDB encadrent tous deux la redistribution en masse de leur catalogue.
Le volume est faible et les images ne sont que des URL, mais publier fait
passer d'un *usage applicatif* à une *publication de jeu de données*.

**À faire :** faire trancher par quelqu'un qui lit les conditions
d'utilisation. C'est le seul point de cette liste qui ne se règle pas par une
commande.

---

## À comprendre, sans nécessairement bloquer

### 4. La clé Firebase Web en clair n'est pas une fuite

`cloudbuild.yaml:17` porte `_VITE_FIREBASE_API_KEY: "AIza…"` au HEAD.
Contre-intuitif mais exact : **les clés Web Firebase sont conçues pour être
publiques** — elles partent déjà dans le bundle frontend. Ce qui protège, ce
sont les règles de sécurité Firestore et la liste des domaines autorisés.

**À faire :** vérifier ces deux protections **avant** de publier, plutôt que
de masquer la clé.

### 5. ~~L'infrastructure devient lisible, et une porte est ouverte~~ — FERMÉE

Identifiant de projet GCP, URL des services Cloud Run, noms de buckets
deviennent publics. Pris isolément ce ne sont pas des secrets. Le risque
était le service GPU `animetix-brain`, qui accordait `run.invoker` à
**`allUsers`** : son `/health` répondait 200 sans clé, donc publier son URL
revenait à publier un bouton « allumer un L4 » (~31 €/jour d'abus possible à
`maxScale=3`).

**Fermé le 2026-09-11 vers 20:00 UTC.** Seul le compte de service
`836616987676-compute@developer.gserviceaccount.com` détient `run.invoker`.
Vérifié des deux côtés :

```
sonde externe sans identité :  GET /health  → 403
rlhf_pipeline (job)          :  POST /generate → 200, « Inference Health: Online »
adaptateur (job)             :  /generate, /moderate, /health → 200 côté brain
```

Il a fallu deux tentatives. La première (08:26 UTC) a tenu quatre minutes :
seul `BrainAPIAdapter` portait le jeton, et toute la couche
`backend/pipeline/` — sept scripts appelant le brain avec leurs propres
clients HTTP — a pris un 403. Corrigé par `2dea99b0` : un helper partagé
`core.utils.cloud_run_identity.brain_headers()` que tout appelant du brain
doit utiliser. Un dict `{"X-API-Key": …}` construit à la main est désormais
un futur 403.

Retour arrière si besoin :
`gcloud run services add-iam-policy-binding animetix-brain --region=europe-west1 --member=allUsers --role=roles/run.invoker`
— instantané, ~40 s de propagation, sans redéploiement.

### 6. Les adresses courriel des commits deviennent publiques

Elles figurent dans les métadonnées de tous les commits. GitHub propose une
adresse `@users.noreply.github.com` pour ceux qui préfèrent.

---

## Ce qui est déjà en ordre — vérifié, pas supposé

- **Licence Apache 2.0** présente à la racine.
- **Aucun fichier d'identifiants n'a jamais été commité.** Zéro occurrence sur
  tout l'historique pour `.env`, `.env.local`, `.env.prod`,
  `serviceAccount.json`, `credentials.json`, `key.json`.
- **Aucune clé privée** (`BEGIN … PRIVATE KEY`), **aucun jeton OpenAI**
  (`sk-…`) ni **GitHub** (`ghp_…`) dans l'historique.
- Les **11 occurrences d'URL Postgres avec mot de passe** sont toutes des
  gabarits : `.env.example`, `docker-compose*`, fixtures de test.
- **`deploy/k8s/secrets.yaml`** (présent uniquement dans l'historique, absent
  du HEAD) ne contient que des valeurs factices — vérifié champ par champ.

---

## Ordre conseillé

1. ~~Déployer le correctif du brain puis retirer `allUsers` (§5).~~ **Fait le
   2026-09-11**, sans GitHub Actions : Cloud Build + `gcloud run deploy`
   directement (la séquence est documentée dans la mémoire du projet).
2. Sortir les fichiers de LFS (§2), le miroir GCS existant déjà.
3. Trancher la question des données tierces (§3) — le seul arbitrage réel.

**Il ne reste plus aucun bloquant dur.** Le jeton Hugging Face (§1) est mort,
la porte du brain (§5) est fermée. Les deux points restants sont des
arbitrages : LFS est une question d'argent (bande passante par clone), les
données tierces une question de conditions d'utilisation. L'ouverture est
possible dès que ces deux-là sont tranchés.
