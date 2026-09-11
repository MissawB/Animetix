# Sketchix — jeu de dessin chronométré noté par CCIP

Date : 2026-09-11. Statut : design validé en brainstorming, prêt pour le plan.

## 1. Le jeu en une phrase

Un personnage de manga/anime apparaît, chaque joueur du salon le redessine le
plus fidèlement possible avant la fin du chrono, puis une IA (CCIP, l'encodeur
d'identité de personnage déjà en prod) rend un pourcentage de ressemblance ;
classement de la manche, cumul sur plusieurs manches. Jeu « entre amis » :
salon partagé par un code à 5 lettres, sans compte pour entrer.

## 2. Décisions prises (et pourquoi)

| Question | Décision | Raison |
| --- | --- | --- |
| Moteur du pourcentage | **CCIP sur le brain GPU** (cosinus dessin ↔ référence) | Répond à « est-ce le même personnage ? » ; 16 221 vecteurs `character_ccip_space` déjà en prod. |
| Format de manche | **Tous dessinent en même temps** le même personnage, chrono partagé | Une manche = une passe par joueur, trafic WS minimal (pas de streaming de traits). |
| Auth & Bx | **Chaque joueur connecté paie son dessin** ; un invité dessine mais n'est pas noté | Règle maison : toute feature GPU = login + Bx. Le salon reste ouvert aux invités. |
| Référence pendant le chrono | **Visible tout le long**, à côté du canvas | Exercice de copie propre ; le score mesure la fidélité, pas la mémoire. |
| Transit du dessin | **A : salon WebSocket + endpoint REST de scoring** qui écrit dans l'état du salon | Bx via `deduct_berrix` (REST), auth DRF classique, pas d'image dans le socket, le client n'affirme jamais sa note. |
| Nom | **Sketchix** — routes `/sketchix/`, `ws/sketchix/<code>/`, `SketchixConsumer` | Lignée Akinetix / Animetix. |

Écartés : tout-WebSocket (facturation transactionnelle dans le consumer, trames
lourdes, GPU bloquant la boucle), scoring différé par tâche (surdimensionné,
latence sur un jeu chrono), Gemini VLM (non déterministe, API externe),
géométrie client seule (pas une IA).

## 3. Salon et déroulé

### 3.1 Transport et identité

- Pages : `/sketchix/` (Entry : créer / rejoindre) et `/sketchix/room/:roomCode/` (Room).
- WebSocket `ws/sketchix/<code>/?cid=…`, `SketchixConsumer(BaseConsumer)`,
  état Redis `sketchix_room_<code>` (TTL 3600 s), calque de `CodeMangaConsumer` :
  `cid` stable par onglet (`useSocket`), l'hôte est le premier arrivé, un
  refresh reprend le même slot, dernier départ = salon supprimé.
- À la connexion, le consumer enregistre `scope["user"].id` (ou `null`) sur le
  slot du joueur. C'est ce lien `cid ↔ user_id` que l'endpoint de scoring
  vérifie : on ne note jamais pour autrui.

### 3.2 État du salon

```text
state: "lobby" | "drawing" | "scoring" | "results" | "final"
host: cid
players: { cid: { name, channel, user_id | null, total_score } }
settings: { difficulty: "Easy" | "Normal" | "Hard",
            round_seconds: 30 | 60 | 90 | 120,
            rounds: 1..5 }
round: { index, character: { title, image, external_id },
         started_at, ends_at,
         submissions: { cid: { thumbnail, score | null, raw | null,
                               recognized_rank | null,
                               status: "pending" | "scored" | "guest" | "failed" } } }
history: [ { character, ranking: [ { cid, name, score } ] } ]
```

Le personnage vient du catalogue `Character` uniquement (pool de popularité
selon la difficulté, mêmes bornes que Code Manga : Easy 150, Normal 450,
Hard 1200), en excluant les titres déjà joués dans ce salon.

### 3.3 Actions du consumer

| Action | Qui | Effet |
| --- | --- | --- |
| `set_player {name}` | tous | pseudo ≤ 20 car. |
| `set_settings {difficulty, round_seconds, rounds}` | hôte, en `lobby` | valeurs hors liste → défaut (Normal / 60 / 3) |
| `start_round` | hôte, en `lobby` ou `results` | tire un personnage, pose `started_at`/`ends_at` serveur, `state = drawing`, arme la bascule |
| `thumbnail {thumbnail}` | tous, en `drawing` (grâce 5 s) ou `scoring` | pose la vignette (≤ 10 Ko) sans toucher au statut — la galerie des connectés |
| `submit_guest {thumbnail}` | tous, en `drawing` (grâce 5 s) ou `scoring` | pose la vignette et `status: guest`, `score: null` — **jamais** de score par ce chemin ; refusé si le slot est déjà `scored` |
| `back_to_lobby` | hôte | remet `lobby`, garde les pseudos, remet les cumuls à 0 |
| `chat {message}` | tous | comme Code Manga (≤ 120 car., 100 derniers) |

Bascules automatiques :

- `drawing → scoring` à `ends_at`, par une tâche `asyncio` armée au
  `start_round`. Filet : si la tâche est perdue (redémarrage du pod), la
  première soumission arrivée après `ends_at` fait basculer l'état.
- `scoring → results` quand tous les joueurs présents ont un statut terminal
  (`scored` / `guest` / `failed`), ou 20 s après l'entrée en `scoring`. Un
  joueur qui quitte pendant `scoring` est retiré et ne bloque plus.
  Slot **en vol** : la vue REST pose `pending` + `inflight_since` AVANT
  l'appel GPU ; un tel slot retient la manche au-delà des 20 s (brain froid,
  L4 scale-to-zero), jusqu'à un plafond dur de 90 s (`SCORING_HARD_CAP_SECONDS`)
  qui clôt la manche quoi qu'il arrive. Un `pending` sans `inflight_since`
  (joueur qui n'a rien envoyé) ne retient rien. Après l'inférence, la vue
  relit le salon : manche close ou index changé → `failed`, 409, **aucun
  débit**.
- `results → final` après la dernière manche (au lieu d'attendre `start_round`).

Diffusion : `broadcast_state` envoie le même payload à tous (pas de masquage
nécessaire), plus `my_id`. Les vignettes des dessins ne sont diffusées qu'à
partir de `results` — pendant `scoring`, seul le statut est visible.

## 4. Scoring

### 4.1 Endpoint

`POST /api/games/sketchix/score/` — `IsAuthenticated`, throttle scoped
`sketchix_score` (10/min/utilisateur). Corps : `room_code`, `cid`, `image`
(PNG base64, ≤ 300 Ko, décodé ≤ 512×512, fond blanc).
En v1 le throttle est le scope partagé `gpu` (30/h/utilisateur), pas un scope
dédié : une passe par manche et cinq manches par partie laissent jouer
plusieurs parties, et coupent un script.

Vérifications, dans l'ordre, avant tout appel GPU :

1. salon existant, sinon 404 ;
2. état `scoring`, ou `drawing` avec `now ≥ ends_at` (tâche de bascule perdue :
   la vue bascule alors elle-même l'état) ; tout au plus 5 s + 20 s après
   `ends_at` — sinon 409 ;
3. `cid` présent et `players[cid].user_id == request.user.id`, sinon 403 ;
4. aucune soumission `scored` déjà posée pour ce `cid` cette manche, sinon 409 ;
5. quota journalier `usage_port.check_quota`, sinon 403 ;
6. solde ≥ `FEATURE_BX_COSTS["sketchix_score"]`, sinon 402.

Ordre d'exécution : **inférence d'abord, débit ensuite**, uniquement si la
note est produite. Divergence assumée avec Vision Quest (qui débite avant) :
un échec du brain pendant une manche chronométrée ne doit pas coûter de Bx.
La vérification de solde en amont (étape 6) rend la course négligeable.

Coût : nouvelle entrée `sketchix_score` dans `berrix_economy.py`, ancre
0,002 $ comme `vision_clip` (une passe CCIP) → 6 Bx.

Réponse 200 : `{score, raw, recognized_rank}`. Effets : écriture dans le
salon (`submissions[cid] = {…, status: "scored"}`), `GameplaySession(
game_mode="sketchix", media_type="Character", target_item=titre,
history=[{score, raw, recognized_rank}], was_won=score ≥ 50)`, puis
`channel_layer.group_send("sketchix_<code>", {"type": "refresh_state"})`.

Échec d'inférence (`InferenceError`, brain injoignable) : `status: "failed"`
dans le salon, 503, **aucun débit**. La partie continue sans cette note.

### 4.2 Service de domaine

`backend/core/domain/services/sketchix_scoring.py`, classe
`SketchixScoringService(inference_engine, vector_store)`, enregistrée dans le
container `core` (`Container.core.sketchix_scoring_service`).

```text
score(png_bytes, character_external_id, reference_image_url) -> ScoreResult
  1. drawing_vec = inference_engine.get_character_embedding(png_bytes)
  2. reference_vec = vector_store.get_by_id("character_ccip_space",
        vector_key("Character", external_id))   # 0 GPU
     absent → get_character_embedding(bytes de l'image de référence),
     mis en cache Redis `sketchix_ref_<external_id>` (TTL 3600 s)
  3. raw = cosine(drawing_vec, reference_vec)
  4. pct = round(clamp((raw − FLOOR) / (CEIL − FLOOR), 0, 1) × 100)
  5. top10 = vector_store.search_by_vector("character_ccip_space", drawing_vec, k=10)
     recognized_rank = index 1-based de la cible dans top10, sinon None
```

`recognized_rank` est de l'explicabilité (« l'IA t'a reconnu parmi 16 221
personnages, rang 3 »), il ne modifie pas le pourcentage.

Un vecteur vide est une panne, pas un résultat : `InferenceError` (même règle
que `VisualIndexService._checked`).

### 4.3 Calibration — mesurée, pas devinée

`FLOOR` et `CEIL` sont des constantes du service, produites par
`scripts/sketchix_calibrate.py` (première tâche du plan, exécuté contre le
brain ou un CCIP local) sur un jeu nommé :

| Paire | Rôle |
| --- | --- |
| canvas blanc 512×512 ↔ référence | plancher absolu |
| gribouillis aléatoire ↔ référence | faux évident |
| 5 autres personnages ↔ référence | faux plausibles |
| image alternative du **même** personnage ↔ référence | plafond réaliste |

`FLOOR` = médiane des « faux » (gribouillis + 5 autres), `CEIL` = médiane des
« même personnage, autre image ». Le tableau des cosinus et la liste des
personnages du jeu sont collés ci-dessous une fois mesurés, et un test
unitaire garde `FLOOR < CEIL`.

**Critère d'arrêt** : si l'écart `CEIL − FLOOR` est trop étroit pour qu'un
croquis au trait se distingue d'un gribouillis (à mesurer aussi : 3 croquis
faits à la main du même personnage), on rediscute le moteur (CLIP anime ou
VLM) **avant** d'écrire l'UI. Un pourcentage qui a l'air juste sans l'être
est exactement la panne que ce projet refuse.

Résultats de calibration (mesurés le 2026-09-11, `scripts/sketchix_calibrate.py`,
CCIP local via `onnxruntime`, CPU) :

| Paire (↔ référence) | cosinus |
| --- | --- |
| canvas blanc | 0.3355 |
| gribouillis | 0.6351 |
| autre personnage 1 (Roronoa Zoro) | 0.5735 |
| autre personnage 2 (Sanji) | 0.5526 |
| autre personnage 3 (Nico Robin) | 0.4443 |
| autre personnage 4 (Tony Tony Chopper) | 0.5408 |
| autre personnage 5 (Nami) | 0.4245 |
| même personnage, image 1 | 0.8675 |
| même personnage, image 2 | 0.8535 |

FLOOR suggéré (médiane gribouillis + autres) : 0.5467 → **0.55**
CEIL suggéré (médiane même personnage) : 0.8605 → **0.86**
Écart CEIL − FLOOR : 0.31 (bien au-dessus du seuil d'arrêt de 0.15).

Jeu de personnages utilisé (Monkey D. Luffy, *One Piece*, personnage
référence très connu ; 5 autres personnages principaux de la même série pour
des « faux plausibles » de style visuel proche) :

- Référence : Monkey D. Luffy — https://cdn.myanimelist.net/images/characters/9/310307.jpg
- Même personnage, image 1 : Luffy (pose alternative) — https://cdn.myanimelist.net/images/characters/12/490123.jpg
- Même personnage, image 2 : Luffy (pose alternative) — https://cdn.myanimelist.net/images/characters/2/62981.jpg
- Autre personnage 1 : Roronoa Zoro — https://cdn.myanimelist.net/images/characters/3/100534.jpg
- Autre personnage 2 : Sanji — https://cdn.myanimelist.net/images/characters/5/136769.jpg
- Autre personnage 3 : Nico Robin — https://cdn.myanimelist.net/images/characters/16/363700.jpg
- Autre personnage 4 : Tony Tony Chopper — https://cdn.myanimelist.net/images/characters/3/100536.jpg
- Autre personnage 5 : Nami — https://cdn.myanimelist.net/images/characters/6/59914.jpg

Note méthodologique : l'API Jikan (mirroir public de MyAnimeList) prévue pour
ce jeu avait ses points de terminaison `/characters/*` en panne (504 constant)
au moment de la mesure — seule l'API AniList a confirmé être désactivée
publiquement pour la même raison ("severe stability issues"). `/v4/anime/{id}/characters`
restait fonctionnel et a fourni les 5 « autres personnages » ainsi que
l'image de référence de Luffy ; les deux images alternatives du même
personnage viennent directement de la page publique
`myanimelist.net/character/40/.../pictures` (même source de données que
Jikan, service non affecté par la panne). Aucune image n'est commitée : les
fichiers locaux utilisés vivent sous `.superpowers/sdd/2026-09-11-sketchix/calib/`
(gitignoré) et les URLs ci-dessus permettent de reproduire le jeu à
l'identique.

Croquis à la main (3 images du même personnage, tracé au trait) : non
mesurés dans cette passe — aucun outil de dessin n'était disponible pour
produire des croquis représentatifs, et l'écart mesuré (0.31) est déjà
largement au-dessus du seuil d'arrêt de 0.15 sur les faux "photographiques".
Une mesure sur de vrais croquis de joueurs reste recommandée avant la mise en
production complète (tâche future), pour confirmer que FLOOR/CEIL séparent
bien un trait maladroit d'un gribouillis aléatoire.

### Mesure 2 — croquis PROXY (2026-09-12)

Aucun humain n'était disponible pour dessiner dans cette passe non plus.
Trois images ont été générées automatiquement à partir de
`reference_luffy.jpg` par un script jetable
(`.superpowers/sdd/2026-09-11-sketchix/calib/make_proxy_sketches.py`, non
commité) : ce sont des **cartes de contours (edge maps)**, pas des dessins à
la main — elles approximent un trait au mieux, sans les déformations, la
simplification ou le style d'un vrai croquis de joueur.

- `sketch_edges_full.png` : niveaux de gris → `ImageFilter.FIND_EDGES` →
  tous les pixels de contour non nuls conservés en noir sur fond blanc,
  recentré sur un canvas 512×512.
- `sketch_edges_thin.png` : même détection, seuil plus haut pour ne garder
  que les ~40 % de pixels de contour les plus forts (simule un trait plus
  léger / plus propre).
- `sketch_coarse.png` : référence réduite à 64×64 puis détection de contours
  puis agrandissement à 512×512 (rendu grossier, façon croquis maladroit).

Résultats (même exécution de `scripts/sketchix_calibrate.py`, même jeu
« autres personnages » et « même personnage » que la Mesure 1) :

| Paire (↔ référence) | cosinus |
| --- | --- |
| canvas blanc | 0.3355 |
| gribouillis | 0.6351 |
| autre personnage 1 (Roronoa Zoro) | 0.5735 |
| autre personnage 2 (Sanji) | 0.5526 |
| autre personnage 3 (Nico Robin) | 0.4443 |
| autre personnage 4 (Tony Tony Chopper) | 0.5408 |
| autre personnage 5 (Nami) | 0.4245 |
| même personnage, image 1 | 0.8675 |
| même personnage, image 2 | 0.8535 |
| croquis proxy — contours complets (`sketch_edges_full.png`) | 0.5401 |
| croquis proxy — contours allégés (`sketch_edges_thin.png`) | 0.7878 |
| croquis proxy — grossier 64×64 (`sketch_coarse.png`) | 0.3707 |

**Décision (règle du contrôleur pour cette passe) :** le jeu note des
dessins au trait sur fond blanc, donc les faux pertinents à comparer au
croquis sont le gribouillis et le proxy grossier — pas les photos couleur
d'autres personnages. Le proxy « contours complets », qui est la
reconstruction la plus fidèle et la plus complète de la silhouette du
personnage de référence, obtient **0.5401** — **en dessous** du gribouillis
aléatoire (0.6351), pas au-dessus. L'écart est négatif (-0.095), donc très
loin de « dépasser nettement » le gribouillis. La règle prévue
(« FLOOR = gribouillis arrondi au centième supérieur si le proxy le dépasse
nettement ») ne s'applique donc pas ici : **les bornes ne sont pas
modifiées** (`FLOOR = 0.55`, `CEIL = 0.86` inchangés).

Point notable pour le suivi humain : avec les bornes actuelles, ce proxy de
contours complets (0.5401) tombe SOUS `FLOOR` (0.55) et rendrait donc 0 %,
alors que le gribouillis aléatoire (0.6351) rend 27 %. Le proxy « contours
allégés » (0.7878, obtenu en ne gardant que les arêtes les plus fortes)
rend au contraire un score élevé, proche du plafond « même personnage ». Ces
deux résultats vont dans des sens opposés et ne permettent pas de trancher :
il est plausible qu'un edge-map dense (bruité, plein de petits segments)
ressemble plus à un gribouillis pour CCIP qu'un edge-map épuré ne ressemble
à un vrai trait de dessin — ou que les proxies générés automatiquement ne
soient tout simplement pas représentatifs de ce qu'un joueur dessine à la
main. Statut : **DONE_WITH_CONCERNS**, remonté sans modification des
bornes.

**Suivi** : un humain doit rejouer `scripts/sketchix_calibrate.py` avec
`--sketches` sur de vrais exports de canvas (dans le salon, après une
manche, le PNG envoyé à `/score/` est `canvas.toDataURL('image/png')` ;
récupérable aussi depuis la console navigateur) avant toute confiance dans
`FLOOR`/`CEIL` pour de vrais dessins de joueurs.

## 5. Frontend

### 5.1 Pages et routes

- `frontend/src/pages/games/SketchixEntry.tsx` — calque de `CodeMangaEntry`.
- `frontend/src/pages/games/SketchixRoom.tsx` — orchestre les 5 états.
- `GameRoutes.tsx` : `/sketchix/` et `/sketchix/room/:roomCode/`.
- `GamesHubPage` : entrée « Sketchix », badge « Social ».
- `hooks/useSocket.ts` : type `'sketchix'` ajouté à l'union.

### 5.2 Composants (`frontend/src/pages/games/components/sketchix/`)

| Composant | Rôle |
| --- | --- |
| `SketchixLobbySetup` | pseudo, réglages hôte (difficulté, durée, manches), liste des joueurs avec pastille connecté / invité ; message invité : « ton dessin sera exposé mais pas noté — connecte-toi pour être classé ». |
| `SketchCanvas` | **nouveau** : `<canvas>` 512×512 logique, `devicePixelRatio` géré, fond blanc, encre noire ; pointer events (souris, tactile, stylet) avec un seul `pointerId` actif ; 3 épaisseurs, gomme, annuler (pile de 30 `ImageData`), effacer ; props `locked`, ref exposant `toPngBlob()` et `toThumbnailJpeg(128)`. Aucune dépendance externe. |
| `SketchixTimer` | compte à rebours dérivé de `ends_at` serveur (jamais d'horloge locale seule). Réutilise `world_boss/TimerRing` si compatible. |
| `SketchixReference` | image + titre du personnage, côte à côte avec le canvas (colonne sur mobile). |
| `SketchixResults` | galerie (vignette, nom, %, badge de reconnaissance, « invité » / « échec IA »), podium de la manche, cumul, boutons hôte. |
| `sketchixTypes.ts` | types du payload `state`. |

### 5.3 Hook et service

`pages/games/hooks/useSketchixRound.ts` : à la transition `drawing → scoring`
(ou au chrono local tombé à 0, le premier des deux), verrouille le canvas,
exporte PNG + vignette, puis :

- connecté (store auth existant) → `sendAction('thumbnail', {thumbnail})` pour
  la galerie, puis `sketchixService.score(roomCode, cid, pngBase64)`
  (`features/games/services/sketchixService.ts`, client HTTP existant) ;
- invité → `sendAction('submit_guest', {thumbnail})`, rien d'autre.

Erreurs : 402 (solde), 403 (quota), 503 (brain) → toast, le salon continue.

Le PNG plein ne va qu'à l'endpoint ; seule la vignette 128×128 JPEG (~6 Ko,
plafond 10 Ko côté serveur) entre dans Redis.

### 5.4 Style

Langage « manga » des pages existantes (halftone, stamp, `font-manga`),
tokens de thème uniquement ; garde `nightInks.guard.test.ts` respectée.

## 6. Garde-fous

- Entrées : PNG ≤ 300 Ko et ≤ 512×512 ; vignette ≤ 10 Ko ; pseudo ≤ 20 car. ;
  réglages hors liste ramenés au défaut.
- Anti-triche : la note ne vient que de la vue REST ; `submit_guest` force
  `score: null` ; un `cid` déjà noté → 409 ; lien `cid ↔ user_id` posé par le
  consumer.
- Coût GPU : une passe CCIP par dessin noté, référence lue du vector store,
  aucun appel spéculatif ni sonde.
- Chrono : `ends_at` serveur fait foi.
- Salon fantôme : TTL 3600 s, suppression au dernier départ.

## 7. Tests

Backend :

- `tests/api/test_sketchix_scoring.py` — service avec `inference_engine` mocké
  (uniquement `inference.inference_engine`, jamais tout le provider) : bornes
  FLOOR → 0 / CEIL → 100 / clamp, `recognized_rank`, référence lue du store vs
  encodée à la volée, vecteur vide → `InferenceError`. Vue : 401 anonyme, 402
  solde, 403 quota, 404 salon, 403 `cid` d'un autre, 409 double soumission ou
  hors fenêtre, 503 sans débit, 200 avec écriture salon + `GameplaySession`.
- `tests/api/test_sketchix_consumer.py` — `WebsocketCommunicator` : lobby,
  réglages hôte-only, tirage sans doublon, `submit_guest` ne pose pas de
  score, bascule `results` quand tous ont soumis, cumul, `final`.
- Test unitaire `FLOOR < CEIL`.

Frontend (vitest + RTL) : `SketchCanvas` (trait → pixels non blancs, annuler
restaure, `locked` ignore les pointer events, `toPngBlob` rend un PNG),
`useSketchixRound` (connecté → service ; invité → `submit_guest` ; 402 →
toast, vérifié par mutation), `SketchixRoom` (les 5 états depuis un
`gameState` fixture), garde thème.

Vérification finale : `cd backend && mypy .` sur tout l'arbre, lint
frontend, suites ciblées, balayage large après fusion.

## 8. Hors périmètre (v1)

Mode « flash puis caché », chacun-son-tour avec streaming des traits,
couleurs, sauvegarde des dessins, classement global. Aucun n'est requis pour
jouer entre amis.
