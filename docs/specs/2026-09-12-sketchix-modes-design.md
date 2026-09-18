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

### Affiche — mesure proxy (2026-09-12)

Mesurée avec `scripts/sketchix_calibrate.py --style poster` (encodeur CLIP
anime, `_load_open_clip(ANIME_CLIP_MODEL_ID)`, CPU), même protocole que la
calibration `character` v1 : canvas blanc, gribouillis, 5 « autres sujets »,
2 « même sujet », et — au lieu de croquis à la main, toujours indisponibles —
les 3 cartes de contours proxy générées depuis la référence par le helper v1
(`make_proxy_sketches.py`, copié tel quel dans
`.superpowers/sdd/2026-09-12-sketchix-modes/calib/`, non commité).

Jeu (*One Piece*, mal_id 21, anime très connu, jaquette MAL comme référence ;
5 autres animes très connus pour des « faux plausibles ») :

- Référence : One Piece — https://cdn.myanimelist.net/images/anime/1244/138851l.jpg
- Même anime, image 1 : https://cdn.myanimelist.net/images/anime/1430/120065l.jpg
- Même anime, image 2 : https://cdn.myanimelist.net/images/anime/1583/119223l.jpg
- Autre anime 1 : Naruto — https://cdn.myanimelist.net/images/anime/1141/142503l.jpg
- Autre anime 2 : Death Note — https://cdn.myanimelist.net/images/anime/1079/138100l.jpg
- Autre anime 3 : Shingeki no Kyojin — https://cdn.myanimelist.net/images/anime/10/47347l.jpg
- Autre anime 4 : Fullmetal Alchemist: Brotherhood — https://cdn.myanimelist.net/images/anime/1208/94745l.jpg
- Autre anime 5 : Bleach — https://cdn.myanimelist.net/images/anime/1541/147774l.jpg

Note méthodologique : `GET /v4/anime/21/pictures` (Jikan) a renvoyé 504
pendant la mesure (même panne que documentée en v1) ; les 2 visuels « même
anime » viennent donc de la page publique
`myanimelist.net/anime/21/One_Piece/pictures` (mêmes URLs `cdn.myanimelist.net`,
service non affecté). Aucune image commitée : fichiers locaux sous
`.superpowers/sdd/2026-09-12-sketchix-modes/calib/` (gitignoré), URLs
ci-dessus pour reproduire.

| Paire (↔ référence, poster) | cosinus CLIP |
| --- | --- |
| canvas blanc | 0.9845 |
| gribouillis | 0.9834 |
| autre anime 1 (Naruto) | 0.9865 |
| autre anime 2 (Death Note) | 0.9824 |
| autre anime 3 (Shingeki no Kyojin) | 0.9889 |
| autre anime 4 (Fullmetal Alchemist: Brotherhood) | 0.9854 |
| autre anime 5 (Bleach) | 0.9886 |
| même anime, image 1 | 0.9861 |
| même anime, image 2 | 0.9835 |
| croquis proxy 1 (contours complets) | 0.9822 |
| croquis proxy 2 (contours allégés) | 0.9824 |
| croquis proxy 3 (grossier) | 0.9828 |

FLOOR suggéré (médiane gribouillis + autres) : **0.9860**
CEIL suggéré (médiane même anime) : **0.9848**
Écart CEIL − FLOOR : **−0.0012** — sous le seuil d'arrêt de 0,15, et négatif :
la médiane « même anime » est en dessous de la médiane des faux.

**Décision : `BOUNDS["poster"]` reste `None`.** Pas seulement un écart trop
étroit : un contrôle direct des embeddings (canvas blanc 512×512 tout blanc
vs jaquette One Piece vs jaquette Naruto, vecteurs normés à 1) montre que
`cos(blanc, Naruto) = 0.9837`, `cos(One Piece, Naruto) = 0.9865` — un canvas
vide et une jaquette d'anime totalement différente sont presque aussi
« proches » l'une de l'autre qu'une paire d'affiches réellement liées. Ce
n'est pas un bug de câblage (le script de calibration appelle exactement le
même `_load_open_clip(...).encode_image` que le service, prétraitement et
normalisation inclus) : ce modèle CLIP (`anime-style-tag-clip`) encode un
« style d'illustration anime » générique, pas l'identité d'une œuvre — toutes
les images de ce jeu (y compris un canvas blanc) vivent dans le même coin
resserré de l'espace, et son signal ne sépare pas un dessin ressemblant d'un
gribouillis pour ce style. Recalibrer avec un autre encodeur (ou une mesure
différente, ex. distance dans `unified_clip_space` après recherche plutôt que
cosinus brut) reste à discuter avant d'ouvrir la note IA pour `poster` — la
vue continue de refuser ce style en 409 tant que `BOUNDS["poster"] is None`.

**Suivi** : cette mesure utilise des jaquettes et des proxies de contours, pas
un vrai croquis de joueur ni un export de canvas réel — comme pour
`character` en v1, la calibration humaine sur de vrais dessins (et,
éventuellement, un changement d'encodeur) reste la tâche de suivi avant mise
en production complète du style affiche.

### Manga — non mesuré (2026-09-12)

**Non calibré : `BOUNDS["manga"]` reste `None`.** Aucune case réelle de
MangaZero n'est disponible localement pour cette tâche (pas de pages
ingérées sur ce poste) et la consigne du plan est explicite : ne pas
substituer une jaquette de manga (noir et blanc ou non) à une vraie case —
la calibration mesurerait alors la couverture, pas la case, et produirait des
bornes qui ont l'air justes sans l'être. L'IA reste refusée pour ce style
(409 avant tout coût) ; le mode gratuit (vote) reste ouvert, il ne dépend
d'aucune calibration. Calibrer `manga` reste une tâche future, dès qu'une
case réelle (ingérée via `animetix-build-sketchix-subjects`) est disponible
pour servir de référence.

### Character — Mesure 3, proxies de trait (2026-09-18)

**Résultat : `BOUNDS["character"]` passe à `None`.** Aucun style n'est plus
calibré ; le jeu est en mode vote pour tous, la vue de score refuse en 409
avant tout coût, le lobby grise « IA » et l'explique.

Le canvas du jeu ne dessine qu'en noir (`INK = '#000000'`, `sketchEngine.ts`).
Les proxies (`scripts/sketchix_proxies.py`, référence Tanjirou Kamado,
AniList `b126071`) imitent donc du trait noir sur blanc, puis, pour savoir ce
qu'apporterait la couleur, des aplats. Encodeur CCIP local, cosinus contre la
photo de référence :

| Paire (↔ référence Tanjirou) | cosinus CCIP |
| --- | --- |
| canvas blanc | 0,314 |
| gribouillis aléatoire | 0,552 |
| 5 autres personnages (photos) | −0,03 → 0,26 |
| trait propre du BON personnage (`clean`) | 0,614 |
| trait épais simplifié (`rough`) | 0,459 |
| trait tremblé (`shaky`) | 0,598 |
| silhouette seule (`blob`) | 0,586 |
| **trait propre d'un AUTRE personnage (Naruto)** | **0,572** |
| aplats colorés du bon personnage (`poster`) | 0,632 |
| aplats + contours du bon personnage (`cartoon`) | **0,926** |
| aplats colorés de Naruto | 0,472 |
| aplats + contours de Naruto | 0,347 |

Avec les bornes v1 (0,55 ; 0,86), le meilleur trait du bon personnage valait
**19 %** et le trait d'un autre personnage **6 %** : un écart de 13 points
entre « le bon » et « le mauvais », dans la zone du gribouillis (27 %). CCIP
ne lit pas l'identité dans du trait noir — il lit la couleur des cheveux, des
yeux, du vêtement. Contre-épreuve avec une ancre elle-même en trait (contours
de Tanjirou comme référence) : le gribouillis monte à 0,837 et les traits des
autres personnages à 0,63-0,77, au niveau du bon (0,70-0,96) — le trait noir
est un « style » pour CCIP, pas une identité.

Ce qui rouvrirait la note pour `character` : **de la couleur sur le canvas**.
Avec des aplats, le bon personnage est à 0,93 et le mauvais à 0,35 — un écart
qui se facture. C'est une évolution du jeu (palette dans `SketchCanvas`), à
remesurer ensuite sur de vrais exports, pas sur des proxies.

**Décision** : un pourcentage qui ne mesure rien ne se facture pas (6 Bx par
dessin). L'échelle v1 reste lisible sous `_CHARACTER_BOUNDS` / `FLOOR` /
`CEIL` comme point de départ pour ce jour-là.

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
