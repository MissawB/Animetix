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

### 1. Un jeton Hugging Face en clair dans l'historique

```bash
git log --all -G"hf_[A-Za-z0-9]{34}" --oneline --name-only
```

Ajouté par `1b0960e8` dans `scripts/deploy/deploy_jobs.py`, retiré par
`919dd69c` — dont le titre est *« security: remove hardcoded Hugging Face
token »*. **Le retrait n'efface pas l'historique.** La valeur correspond au
motif d'un vrai jeton (`hf_` + 34 caractères), pas à un gabarit.

**À faire :** le révoquer sur Hugging Face. Plus sûr et bien plus simple
qu'une réécriture d'historique. Vérifier s'il s'agit du même que le secret
`HF_TOKEN` encore monté en production — si oui, en régénérer un.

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

### 5. L'infrastructure devient lisible, et une porte est ouverte

Identifiant de projet GCP, URL des services Cloud Run, noms de buckets
deviennent publics. Pris isolément ce ne sont pas des secrets. Mais le service
GPU `animetix-brain` accorde `run.invoker` à **`allUsers`**, et son `/health`
répond 200 sans aucune clé : publier son URL revient à publier un bouton
« allumer un L4 ». À `maxScale=3` et ~0,43 €/h, un abus soutenu coûte de
l'ordre de **31 €/jour**.

**À faire :** déployer le correctif de signature par jeton d'identité (déjà
fusionné dans `main`), puis retirer `allUsers` — **avant** l'ouverture, pas
après.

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

1. Révoquer le jeton Hugging Face (§1) — quelques minutes, à faire de toute
   façon, public ou non.
2. Déployer le correctif du brain puis retirer `allUsers` (§5).
3. Sortir les fichiers de LFS (§2), le miroir GCS existant déjà.
4. Trancher la question des données tierces (§3) — le seul arbitrage réel.

Les points 1 et 2 sont à faire **indépendamment** de toute ouverture : ce sont
des correctifs de sécurité, pas des préalables administratifs.
