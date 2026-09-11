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

### 2 & 3. ~~Git LFS~~ et ~~données tierces~~ : c'étaient les mêmes fichiers — SORTIS DU DÉPÔT

Mesure par répertoire, le 2026-09-11 :

| Répertoire | Poids LFS | Nature |
| --- | --- | --- |
| `data/processed/` | **102 Mo** (13 fichiers) | **le catalogue tiers complet** : 41 Mo de personnages, 9 Mo de couvertures manga, toutes les racines AniList/TMDB/IGDB |
| `data/artifacts/` | 16 Mo (20 fichiers) | cartes de correspondance et espaces latents dérivés |
| `frontend/public/img/**` | 33 Mo (58 fichiers) | images **maison** : UI, modes, styles de la Forge, logos |
| reste | 1 Mo | — |

La première version de cet audit avait chiffré les données tierces sur deux
fichiers de `data/artifacts/` (500 fiches IGDB, 2 155 correspondances TMDB).
**Elle sous-comptait d'un ordre de grandeur** : `data/processed/` porte le
catalogue entier, et c'est lui qui faisait les deux tiers du poids LFS.

**Fait le 2026-09-11 :** les 33 fichiers de `data/processed/` et
`data/artifacts/` ne sont plus suivis par git. GCS
(`gs://animetix-deploy-assets`, bucket **privé**) est la seule source de
vérité — il l'était déjà pour la production. Poste local :
`scripts/deploy/gcp/hydrate_assets_from_gcs.sh`.

Conséquences :

- **LFS : 152 → ~35 Mo**, uniquement des images maison. Et épuiser ce quota
  ne coûte rien sans data pack : ça bloque les téléchargements LFS jusqu'au
  mois suivant, ce qui ne touche que le poste d'un contributeur — le
  déploiement n'y touche plus.
- **Le HEAD public ne contient plus le catalogue tiers.** La question des
  conditions d'utilisation se réduit à *utiliser* ces données dans
  l'application, ce qui est déjà le cas, et non plus à les *publier*.
- Tests : 242 avec données, 236 + 6 ignorés sans — vérifié en masquant les
  fichiers. Un seul test a dû apprendre à s'ignorer, comme les cinq autres
  le faisaient déjà.

**Limite à connaître :** `git rm` retire du HEAD, pas de l'historique. Un
clone standard ne télécharge que les objets LFS du commit extrait, donc la
bande passante est protégée ; mais quelqu'un qui remonte l'historique y
trouve encore le catalogue. La purge complète (`git filter-repo`) réécrit
tous les SHA et casse tout clone existant — à ne faire que si les conditions
d'utilisation l'exigent, et pas pendant qu'un autre processus travaille dans
l'arbre.

---

## À comprendre, sans nécessairement bloquer

### 4. La clé Firebase Web en clair n'est pas une fuite — VÉRIFIÉ ET DURCI

`cloudbuild.yaml:17` porte `_VITE_FIREBASE_API_KEY: "AIza…"` au HEAD.
Contre-intuitif mais exact : **les clés Web Firebase sont conçues pour être
publiques** — elles partent déjà dans le bundle frontend. Ce qui compte,
c'est ce que la clé *permet*. Vérifié le 2026-09-11 :

| Protection | État |
| --- | --- |
| C'est bien la clé **navigateur** (comparée à `gcloud services api-keys get-key-string`) | ✅ |
| La clé **Vertex AI** du projet, facturable, dans l'historique git | ✅ **zéro commit** |
| Restriction à des API | ✅ identitytoolkit, securetoken, firebaseinstallations, firebase |
| Domaines autorisés de l'authentification | ✅ liste fermée (`animetix.xyz`, `www`, Cloud Run, Space HF, `localhost`) |
| Authentification anonyme | ✅ désactivée |
| Authentification par SMS — la seule qui coûte | ✅ désactivée |
| Firestore | ✅ **API non activée** : rien à lire avec cette clé |
| Restriction par **référent HTTP** | ✅ **ajoutée le 2026-09-11** (dix motifs, calqués sur les domaines autorisés) |

La restriction par référent est vérifiée par l'API elle-même : un appel à
`accounts:signUp` avec un référent étranger rend **403**, le même appel avec
`Referer: https://animetix.xyz/` rend **400** — la clé est acceptée, c'est la
validation normale du corps vide qui répond.

```bash
gcloud services api-keys describe projects/animetix/locations/global/keys/d49f7bb5-5a32-4057-94cb-6014b9d3db53 --format="yaml(restrictions)"
```

Reste ouvert à la clé, et c'est vrai de toute application Firebase : tenter
une connexion par courriel/mot de passe depuis un domaine autorisé. C'est le
comportement attendu d'une clé publique.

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
2. ~~Sortir les fichiers de LFS (§2).~~ **Fait le 2026-09-11.**
3. ~~Trancher la question des données tierces (§3).~~ **Réduite** : le
   catalogue n'est plus dans le HEAD ; il reste dans l'historique et dans un
   bucket privé.

**Tout ce qui pouvait se régler par une commande est réglé.** Le jeton
Hugging Face (§1) est mort, la porte du brain (§5) est fermée, le catalogue
tiers est sorti du dépôt (§2 & 3), la clé Firebase est vérifiée et durcie
(§4). Il reste **une seule décision**, et elle n'est pas technique :

- **L'historique.** Le catalogue y est encore. Le laisser est défendable
  (un clone ne le télécharge pas, et il n'est plus servi au HEAD) ; le purger
  demande une réécriture complète qui casse tout clone existant. À trancher
  en connaissant les conditions d'utilisation d'IGDB et TMDB.

Tout le reste est fait. La bascule en public est une case à cocher.
