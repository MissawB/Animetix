# Sketchix v2 — page d'avant-partie, modes, styles et hardcore

Date : 2026-09-12. Statut : design validé en brainstorming, prêt pour le plan.
Étend `2026-09-11-sketchix-design.md` (v1 : salon, chrono, note CCIP sur
personnage). Tout ce qui n'est pas redit ici reste tel qu'en v1.

## 1. En une phrase

Avant d'entrer dans un salon, on choisit un **mode** (IA notée en Bx, ou
gratuit au vote), un **style** de sujet (personnage, case de manga, affiche
d'anime) et un interrupteur **hardcore** (l'image est déformée par des
filtres ; l'original est révélé aux résultats).

## 2. Décisions prises

| Question | Décision | Raison |
| --- | --- | --- |
| Mode gratuit | **Vote entre joueurs**, un vote par joueur et par manche, pas pour soi, score = votes reçus | Zéro GPU, zéro Bx, très « entre amis ». |
| Source des planches | **MangaZero** (HF `jianzongwu/MangaZero`, annotations de 43 000 pages / 427 000 cases de séries connues), **curaté**, images hébergées dans le bucket privé | Aucune base de planches iconiques sous licence n'existe ; Manga109 est académique seulement ; MangaZero croise nos titres du catalogue et donne le découpage des cases. Même régime légal que le lecteur Suwayomi. |
| Unité en mangaka | **La case dominante** d'une page, pas la page entière | Lisible en 60 s ; la `caption` sert d'indice. |
| Hardcore : référence de la note | **L'original non filtré** | Le sel du mode est de comprendre ce qui se cache ; l'original est révélé aux résultats. |
| Notation par style | CCIP pour personnage, **CLIP anime** pour affiche et manga ; bornes **séparées et mesurées** ; **un style non calibré refuse le mode IA (409, zéro Bx)** | On ne facture jamais un chiffre non mesuré ; le gratuit reste ouvert. |
| Où vit la page | `/sketchix/` **devient** la page d'avant-partie (comme `/covertest/`) | Une seule entrée ; l'hôte garde la main dans le lobby. |
| Architecture | **A : étendre le salon existant** (réglages, sujet généralisé, action `vote`, état `voting`) | Réutilise clés par joueur, fenêtre, chrono, galerie. |

Écartés : un jeu par style (duplication), gratuit hors WebSocket (le vote est
multijoueur), vote pondéré, choix manuel des filtres, pages entières.

## 3. Page d'avant-partie et réglages

### 3.1 Page `/sketchix/`

Trois choix puis deux actions, langage visuel des lobbies existants :

1. **Mode** — « IA » (note CCIP/CLIP, 6 Bx par dessin, connexion requise
   pour être noté) ou « Gratuit » (0 Bx, vote entre joueurs).
2. **Style** — « Personnage », « Mangaka » (cases MangaZero), « Affiche »
   (jaquettes d'anime du catalogue).
3. **Hardcore** — interrupteur, description en une ligne.

Puis « Créer le salon » (`navigate('/sketchix/room/<code>/', { state:
{ settings } })` ; l'hôte envoie `set_settings` dès la connexion) ou
« Rejoindre » par code (les réglages sont ceux du salon). Le lobby du salon
affiche mode / style / hardcore ; l'hôte peut encore les changer (lobby
seulement) ; difficulté, durée, manches restent dans le lobby.

Le badge « Bêta » reste tant que la calibration humaine n'est pas faite.

### 3.2 Réglages

```text
settings: { difficulty, round_seconds, rounds,          # v1
            mode: "ai" | "free",                        # défaut "ai"
            style: "character" | "manga" | "poster",   # défaut "character"
            hardcore: bool }                            # défaut false
```

`normalize_settings` applique la règle v1 (clé absente = garder, valeur
invalide = défaut). `set_settings` reste réservé à l'hôte, en `lobby`.

## 4. Sujets et sources

`round.character` devient `round.subject` :

```text
subject: { kind: "character" | "manga" | "poster",
           title, external_id,
           image,              # ce que le joueur voit (URL, ou data-URL filtrée en hardcore)
           caption?: str,      # mangaka : légende de la case, affichée comme indice
           original_image?: str,   # hardcore : URL de l'original, MASQUÉ hors results/final
           filters?: [str] }       # hardcore : filtres appliqués, affichés aux résultats
```

| Style | Source | Pool par difficulté | Référence pour la note |
| --- | --- | --- | --- |
| character | catalogue `Character` (v1) | rang 150 / 450 / 1200 | CCIP, `character_ccip_space`, clé `Character:<id>` |
| poster | catalogue `Anime` (`title`, `image` = jaquette, `id`) | mêmes bornes | CLIP anime, `unified_clip_space`, clé `Anime:<id>` — déjà en base, zéro GPU |
| manga | table `SketchixSubject` | `rank` = popularité du manga dans le catalogue | CLIP anime, encodé à la volée à la 1re manche, cache 1 h |

Les titres déjà joués dans le salon sont exclus, comme en v1.

### 4.1 Modèle `SketchixSubject`

```text
SketchixSubject
  kind         CharField (indexé)            # "manga" en v2
  title        CharField                     # titre du manga (catalogue)
  series_slug  CharField                     # slug MangaZero
  external_id  CharField                     # id du Manga dans le catalogue
  image        ImageField(upload_to="sketchix/manga/")   # storage par défaut → bucket privé en prod
  caption      TextField(blank)
  rank         IntegerField (indexé)         # popularité, plus petit = plus connu
  source_ref   CharField                     # "<série>/<page>.jpg#frame<n>"
  created_at
  unique (source_ref)
```

`image.url` est une URL signée par le storage (bucket privé ; en dev le
`MEDIA_URL` local). Elle est posée dans `subject.image` au `start_round` ;
rien n'entre dans l'image Docker. Migration + `schema.yaml` régénéré sur
SQLite.

### 4.2 Ingestion — commande `animetix-build-sketchix-subjects`

Une fois, idempotente, comme `build_visual_index` :

1. `hf_hub_download("jianzongwu/MangaZero", "annotations.json")` (400 Mo ;
   `image_path` = `<série>/<page>.jpg`, `frames[]` avec `bbox`, `characters`
   (`type` 0 = visage net), `dialogs`, `caption`). Les images ne sont pas
   redistribuées : elles s'obtiennent en suivant les instructions du dépôt
   DiffSensei et sont passées en `--pages-dir`.
2. Correspondance série ↔ catalogue `Manga` : slug normalisé vs titres
   normalisés (`difflib`, seuil 0,85) ; sans correspondance, la série est
   ignorée (elle n'aurait pas de rang).
3. Par page, **la case dominante** : bbox ≥ 35 % de la page, ≥ 1
   personnage `type 0`, ≤ 2 bulles. Une page sans case éligible est ignorée.
4. Recadrage, côté max 768 px, JPEG q85, `default_storage` sous
   `sketchix/manga/<série>/<page>_<n>.jpg` ; `SketchixSubject` créé ou mis à
   jour (`source_ref` unique). `--limit` (défaut 800), `--series` pour
   restreindre, `--dry-run` qui imprime la sélection sans écrire.

### 4.3 Hardcore au `start_round`

Le consumer charge les octets de l'original (`safe_http_request` sur l'URL
catalogue, ou `default_storage.open` pour un `SketchixSubject`), applique
`apply_hardcore(bytes, seed=f"{code}:{index}")`, pose `subject.image` =
data-URL JPEG ≤ 120 Ko, `subject.original_image` = URL d'origine,
`subject.filters` = noms appliqués. `public_state` masque `original_image`
hors `results`/`final`. Si l'original est illisible (URL morte, image
corrompue), la manche part **sans** hardcore pour ce sujet, avec un message
système dans le salon — jamais une manche vide.

## 5. Notation par style

```text
TARGETS = {
  "character": Target(encoder="ccip", collection="character_ccip_space", media_type="Character"),
  "poster":    Target(encoder="clip", collection="unified_clip_space",   media_type="Anime"),
  "manga":     Target(encoder="clip", collection=None,                   media_type=None),
}
BOUNDS = { "character": (0.55, 0.86), "poster": None, "manga": None }   # None = non calibré

reference_vector(style, external_id, image_bytes_or_url) -> List[float]
    collection → vector_store.get_vector(collection, vector_key(media_type, external_id)) ; absent → encode
    sans collection → encode (get_image_embedding(bytes, model_id=ANIME_CLIP_MODEL_ID))
score_drawing(style, png, reference_vec, external_id) -> ScoreResult
    bornes de BOUNDS[style] ; recognized_rank seulement si une collection existe
```

- CLIP = `inference_engine.get_image_embedding(bytes, model_id=ANIME_CLIP_MODEL_ID)`,
  le même encodeur que la recherche visuelle ; une passe par dessin, même prix
  `sketchix_score` (6 Bx) pour les trois styles.
- **Style non calibré** (`BOUNDS[style] is None`) : la vue répond 409
  `« Style non calibré pour la note IA »` **avant** toute inférence, zéro Bx ;
  la page d'avant-partie grise « IA » pour ce style avec la même phrase (la
  liste des styles calibrés est exposée par `GET /api/v1/game/sketchix/config/`).
- Hardcore : la référence est toujours l'original.
- Calibration : `scripts/sketchix_calibrate.py --style poster|manga` choisit
  l'encodeur ; même protocole qu'en v1 (blanc, gribouillis, 5 autres, 2
  « même sujet », croquis proxy) ; résultats collés dans ce document
  (section 9). La calibration humaine sur vrais exports reste le suivi, ×3.

## 6. Mode gratuit : le vote

Avec `settings.mode == "free"` :

- Personne n'appelle `/score/` : à la fin du chrono, **tous** envoient
  `submit_guest` (vignette 128 px), connectés compris ; le hook le sait par
  `mode`. Statut `guest` pour tous.
- `scoring → voting` dès que tous ont soumis (ou après `SCORING_SECONDS`) ;
  `voting` dure `VOTING_SECONDS = 30` (chrono serveur `voting_until`), fin
  anticipée quand tous les présents ont voté. `public_state` révèle les
  vignettes dès `voting`.
- Action `vote { cid }` : refusée hors `voting`, pour soi, ou si `cid` absent ;
  un vote par joueur et par manche, écrit dans
  `sketchix_vote_<code>_<index>_<cid_votant>` (un écrivain par clé, comme les
  statuts) ; le consumer agrège.
- `finish_round` en `free` : `score` = votes reçus (entier), tri décroissant,
  égalité = même rang, cumul dans `total_score`. En `ai`, inchangé.
- Résultats : « 3 votes » à la place de « 82 % », pas de badge de reconnaissance.
- Un seul joueur présent : `voting` est sauté, score 0.
- Le mode ne change qu'au lobby.

## 7. Hardcore : les filtres

Module pur `backend/core/domain/services/sketchix_filters.py` (PIL seul) :
`apply_hardcore(image_bytes: bytes, seed: str) -> HardcoreResult(image_bytes,
filters: List[str])`. Compose **2 à 3 filtres** tirés au sort (graine =
`code:index`, reproductible) parmi :

| Filtre | Effet | Paramètre tiré |
| --- | --- | --- |
| `pixelate` | mosaïque | bloc 12–28 px |
| `blur` | flou gaussien | rayon 4–9 |
| `posterize` | 2–3 bits par canal | 2–3 |
| `invert` | négatif | — |
| `edges` | contours seuls (`FIND_EDGES` + seuil) | seuil 40–90 |
| `swirl` | déformation polaire | angle 60–140° |
| `tiles` | découpe 3×3 et permutation des cases | permutation |
| `hue_shift` | rotation de teinte | 90–270° |

Règles : jamais `edges` + `pixelate` ensemble ; toujours au moins un filtre
« silhouette » (`blur`, `posterize`, `invert`, `hue_shift`) ; sortie JPEG q70,
côté max 512, ≤ 120 Ko (si plus lourd, q60 puis 384 px). Les noms des filtres
sont affichés aux résultats (« Pixelisé + Négatif + Vrille ») à côté de
l'original révélé.

## 8. Frontend

- `SketchixEntry` → page d'avant-partie (mode / style / hardcore, « Créer »
  avec `state.settings`, « Rejoindre »). `GET /game/sketchix/config/` donne
  les styles calibrés pour griser « IA ».
- `SketchixRoom` : à la connexion, si `location.state?.settings`, l'hôte envoie
  `set_settings` une fois ; le lobby affiche les trois réglages ; nouvel état
  `voting` → `SketchixVote` (galerie cliquable, pas soi, un vote, chrono
  `voting_until`) ; résultats : « N votes » en gratuit, original + filtres en
  hardcore, `caption` comme indice en mangaka (sous la référence pendant le
  dessin).
- `useSketchixRound` reçoit `mode` : en `free`, `submit_guest` pour tous,
  jamais `score` (vérifié par mutation).
- Types alignés sur `public_state` ; aucune couleur en dur.

## 9. Résultats de calibration (poster, manga)

_À remplir par la tâche de calibration du plan (proxies), puis par la mesure
humaine._

## 10. Tests

Backend : `normalize_settings` (3 réglages), `voting` (entrée, fin
anticipée, 30 s, sauté seul), `finish_round` free (votes, égalités),
`public_state` (vignettes en `voting`, `original_image` masqué) ;
`sketchix_filters` (taille conservée, règles de composition, graine, ≤ 120 Ko) ;
consumer (`vote` : pas soi, un seul, hors `voting` ; sujet par style ; hardcore
data-URL + original ; repli sans hardcore) ; scoring (cible par style,
référence en base pour `poster`, encodée pour `manga`, 409 non calibré sans
débit) ; ingestion (case dominante sur une fixture `annotations.json`,
correspondance de séries, idempotence, storage mocké) ; `config/` ; migration.

Frontend : page d'avant-partie (choix, `state.settings`, « IA » grisé) ; Room
(`set_settings` à la connexion, une fois) ; hook (`free` → `submit_guest`) ;
`SketchixVote` ; résultats gratuit / hardcore / caption ; garde thème.

## 11. Hors périmètre (v2)

Classement global, vote pondéré, choix manuel des filtres, pages entières,
pages Suwayomi.
