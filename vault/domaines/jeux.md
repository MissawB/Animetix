---
domaine: jeux
statut: partiel
maj: 2026-08-11
---

# Jeux

## En une phrase

Une quinzaine de modes de jeu autour du catalogue anime/manga — deviner une œuvre, la reconnaître à
sa couverture ou à son générique, jouer en salon temps réel — dont la plupart tournent sans compte
et sans IA, et dont une minorité coûte de l'argent réel à chaque partie.

## Pourquoi c'est comme ça

**La ligne de partage n'est pas « jeu simple / jeu compliqué », c'est « CPU / GPU ».** Un jeu qui ne
fait que comparer des attributs du catalogue est jouable sans compte ; un jeu qui appelle un modèle
exige un compte et débite des Berrix. La règle est écrite noir sur blanc dans le docstring de la
classe de base commune
([`api/games/base.py:1-11`](../../backend/api/animetix/api/games/base.py)), qui va jusqu'à
interdire nommément aux vues GPU d'en hériter :

> *« NB : réservé aux jeux CPU. Les vues Bx/GPU (paradox, vs_battle, akinetix_rl…) gardent leur
> propre `permission_classes = [IsAuthenticated]` — ne PAS les faire hériter de cette base. »*

`CpuGameAPIView` porte le couple `permission_classes = [AllowAny]` + `throttle_classes =
[CpuGameThrottle]` ([`base.py:19-21`](../../backend/api/animetix/api/games/base.py)). Le même
docstring rappelle pourquoi cette classe existe : le couple était recopié sur ~33 vues.

**Le throttle des jeux CPU est une classe à part, et ce choix a une raison.** `CpuGameThrottle`
hérite de `SimpleRateThrottle` et **pas** de `ScopedRateThrottle`, parce que ce dernier réécrit son
`scope` depuis `view.throttle_scope` à chaque requête — donc annulerait tout throttle sur une vue
qui ne déclare pas de scope ([`throttles.py:28-44`](../../backend/api/animetix/api/throttles.py)).
Historique noté dans le même fichier : les seuls plafonds étaient journaliers (`anon 100/day`), si
agressifs sur les jeux qu'on les avait carrément désactivés (`throttle_classes = []`), supprimant
toute protection.

**Deux transports, pas un.** Les modes solo passent par HTTP/DRF ; les modes en salon (Undercover,
CodeManga, Quiz Who en duel, Duel Arena) passent par des consumers WebSocket Channels
([`routing.py`](../../backend/api/animetix/routing.py)). Un mode temps réel peut donc n'avoir
**aucune** route HTTP et être parfaitement jouable.

## Où ça vit

- [`backend/api/animetix/urls/domains/games_urls.py`](../../backend/api/animetix/urls/domains/games_urls.py)
  — la table des routes. `grep -c "name=" …` rend **52**.
- [`backend/api/animetix/api/games/`](../../backend/api/animetix/api/games/) — une vue par mode,
  plus [`base.py`](../../backend/api/animetix/api/games/base.py).
- [`backend/api/animetix/routing.py`](../../backend/api/animetix/routing.py) et
  [`backend/api/animetix/consumers/`](../../backend/api/animetix/consumers/) — les modes temps réel.
- [`backend/core/domain/services/`](../../backend/core/domain/services/) — la logique de chaque mode
  (`akinetix_engine.py` 508 l., `undercover_service.py` 443 l.,
  [`world_boss/`](../../backend/core/domain/services/world_boss/),
  [`akinetix/`](../../backend/core/domain/services/akinetix/)).
- [`backend/core/domain/services/berrix_economy.py`](../../backend/core/domain/services/berrix_economy.py)
  — le prix en Bx de chaque mode payant.
- [`frontend/src/features/games/routes/GameRoutes.tsx`](../../frontend/src/features/games/routes/GameRoutes.tsx)
  — **28** `<Route>`, pour 28 pages dans
  [`frontend/src/pages/games/`](../../frontend/src/pages/games/).

Cartes : [[backend-api-animetix-api-games]], [[backend-core-domain-services]],
[[frontend-src-features-games-routes]], [[frontend-src-pages-games]],
[[backend-api-animetix-consumers]].

## Ce qui marche vraiment

### Le README est honnête, et c'est rare — mais sa table est incomplète

[README.md:41](../../README.md) annonce, juste avant la table des modes : « *Every mode below is
routed, playable, and backed by a real domain service.* » La table qui suit
([README.md:45-59](../../README.md)) compte **15 lignes de mode** : Classic Game, Akinetix,
Akinetix RL, Animinator (Oracle), The Forge, Vs Battle Arena, Emoji Decode, Blindtest, Quiz Who?,
Covertest, The Paradox, Daily Challenge, World Boss Raids, Duel Arena, Undercover / CodeManga.

**Vision Quest n'y figure pas** — et c'est cohérent, parce que le README le range plus bas, dans sa
section « Known Limitations », avec la mention exacte : « *Vision Quest (the game route resolves the
wrong service)* » ([README.md:272](../../README.md)). La phrase d'introduction de la table est donc
littéralement vraie : c'est bien une table des modes qui marchent, pas un inventaire.

### Vision Quest : le mode est routé, et il est cassé au câblage — deux fois

C'est le seul écart franc entre ce qui est servi et ce qui marche, et il vaut d'être détaillé parce
qu'il illustre exactement ce que la garde de câblage DI (voir [[architecture-hexagonale-di]]) ne
sait **pas** attraper.

Les trois vues injectent `Provide[Container.core.vision_service]`
([`vision.py:25`, `:53`, `:110`](../../backend/api/animetix/api/games/vision.py)). Or ce provider
rend `AdvancedVisionService`
([`core_services.py:39-42`](../../backend/api/animetix/containers/core_services.py)), pas le service
du jeu — lequel existe pourtant sous le nom `vision_quest_service`, à quelques lignes de là
([`core_services.py:68-74`](../../backend/api/animetix/containers/core_services.py)), et rend
`VisionQuestDomainService`.

Ce que les vues appellent, et ce que chaque classe déclare vraiment :

| appel | ligne | `AdvancedVisionService` | `VisionQuestDomainService` |
| --- | --- | --- | --- |
| `get_state(port)` | `vision.py:28`, `:79`, `:116` | non | non |
| `save_state(port, state)` | `vision.py:89`, `:212` | non | non |
| `select_secret(data)` | `vision.py:71` | non | **oui** (`:17`) |
| `calculate_score(...)` | `vision.py:158` | non (`calculate_visual_resemblance`) | **oui** (`:30`) |

Relevé par `grep -n "    def \|^class " backend/core/domain/services/advanced_vision_service.py` (10
méthodes : `get_unified_embedding`, `detect_visual_attributes`, `get_style_embedding_with_lora`,
`identify_artist_style`, `get_character_face_embedding`, `translate_manga_page`,
`process_manga_page`, `calculate_visual_resemblance`, `vlm_rerank`, plus `__init__`) et sur
`vision_quest_service.py` (`select_secret`, `get_image_style_info`, `calculate_score`,
`check_victory`, plus `__init__`).

Donc **corriger le provider ne suffirait pas** : `get_state` / `save_state` n'existent sur aucun des
deux. `grep -rn "def get_state\|def save_state" backend/ --include=*.py` rend **8 lignes**, sur
`akinetix_service.py`, `blind_test_service.py`, `paradox_service.py`, plus le port asynchrone
`state_port.py` et son adaptateur — jamais sur un service de vision. La toute première requête,
`GET game/vision/state/`, lève donc un `AttributeError`. Aucune de ces 8 lignes ne couvre le cas ;
cette recherche ne couvre en revanche que `backend/`, et que les méthodes déclarées par un `def`.

Pourquoi la garde de câblage ne le voit pas : elle inspecte les appels
`self.<attribut>.<méthode>()` **à l'intérieur des classes de service**
([`test_container_wiring_guard.py:124-138`](../../tests/api/test_container_wiring_guard.py)). Ici
l'appel a lieu dans une **vue**, sur un paramètre résolu par `Provide[...]` : hors champ.

### Ce qui tourne sans compte, et ce qui coûte

**Sans compte** (héritage de `CpuGameAPIView`, donc `AllowAny` + 60 req/min) : Akinetix classique,
Classic, Blindtest, Covertest, Emoji, Quiz Who solo, World Boss (page active + leaderboard),
Animinator *guess*, les salons publics Undercover, le statut de tâche Archetypist, et les deux vues
d'état/démarrage de Vision (qui plantent, voir ci-dessus).

**Avec compte** (`permission_classes = [IsAuthenticated]`, déclaré explicitement) : Akinetix RL
(3 vues, `akinetix_rl.py:17/35/83`), Animinator *ask* (`animinator.py:22`), Archetypist *start*
(`archetypist.py:32`), Duel (3 vues, `duel.py:18/52/90`), World Boss *question* et *answer*
(`world_boss.py:194`, `:264`), Paradox *start* (`paradox.py:74`), Vision *guess*
(`vision.py:104`), et deux vues fonction de Vs Battle (`vs_battle.py:85`, `:173`).

**Le prix est une constante, pas une estimation.** Les modes payants débitent tous par un
`FEATURE_BX_COSTS[...]` lu dans
[`berrix_economy.py:95-139`](../../backend/core/domain/services/berrix_economy.py) :

| mode | clé | Bx | où le débit a lieu |
| --- | --- | --- | --- |
| Vision Quest | `vision_clip` | 6 | `api/games/vision.py:143` |
| Animinator | `animinator` | 6 | `api/games/animinator.py:77` |
| The Paradox | `paradox` | 8 | `api/games/paradox.py:118` **et** `api/streams.py:89` |
| Vs Battle | `vs_battle` | 12 | `api/games/vs_battle.py:120` |
| Akinetix RL | `akinetix_rl` | 12 | `api/games/akinetix_rl.py:67` |
| Emoji Decode | `emoji_stream` | 6 | `api/streams.py:54` **uniquement** |
| The Forge (fusion) | `creative_fusion` | 78 | `api/games/archetypist.py:50` |

Relevé par `grep -rn "FEATURE_BX_COSTS\[" backend/api/ --include=*.py`, qui rend **34 lignes** sur
tout le backend, dont **6** dans `api/games/`. `streams.py:29` n'y apparaît qu'une fois — c'est le
helper partagé `_charge_bx_or_402`, dont les clés sont passées en chaîne aux lignes 54 et 89, hors de
portée de ce grep. C'est pour ça que le chemin SSE ne se voit pas en cherchant `FEATURE_BX_COSTS`.

**Emoji apparaît deux fois dans cette note, et ce n'est pas une contradiction.** Les cinq vues du jeu
Emoji héritent toutes de `CpuGameAPIView` (`emoji.py:84`, `:125`, `:163`, `:267`, `:307`) et ne
débitent rien : c'est bien un mode gratuit, comme écrit plus haut. Mais il existe **un second chemin**
— la vue SSE `EmojiStreamView` (`streams.py:35`), routée sur `stream/emoji/`
([`ai_ml_urls.py:213`](../../backend/api/animetix/urls/domains/ai_ml_urls.py)) — qui facture 6 Bx
([`streams.py:54`](../../backend/api/animetix/api/streams.py)). Or
`grep -rn "stream/emoji\|stream/paradox" frontend/src` ne rend **aucune ligne** : rien dans le
frontend n'appelle ces deux routes. Elles sont servies, facturantes, et injoignables par un joueur.

Même situation pour Paradox : `ParadoxStreamView` (`streams.py:66`, débit en `:89`, routée en
[`ai_ml_urls.py:215-218`](../../backend/api/animetix/urls/domains/ai_ml_urls.py)) est un **second**
site de débit `paradox`, également sans consommateur frontend.

Détail qui compte : **Paradox est mixte** sur son chemin HTTP normal. `ParadoxGameStartView` est
authentifié et débite (`paradox.py:74`, `:116-120`), tandis que `ParadoxGameStateView` et
`ParadoxGameGuessView` sont explicitement `AllowAny` (`paradox.py:23`, `:180`). Le coût est donc payé
une fois à l'ouverture de la partie, pas à chaque coup — **sur le flux qu'un joueur emprunte
réellement**. Dans le code, ce raisonnement ne couvre pas le second site de débit ci-dessus.

Les plafonds effectifs viennent de
[`settings.py:308-314`](../../backend/api/animetix_project/settings.py) : `anon 100/day`,
`user 1000/day`, `anon_burst 30/min`, `user_burst 120/min`, `cpu_game 60/min`, `gpu 30/hour`. Les
vues de jeu authentifiées **ne déclarent pas** de `throttle_classes` (sauf les deux de World Boss,
`world_boss.py:195` et `:265`) : elles retombent donc sur les quatre classes par défaut, pas sur le
scope `gpu`.

### Akinetix RL n'apprend rien

Le README le dit lui-même, dans « Implemented but dormant » : « *no reinforcement-learning policy is
trained or served; the mode runs the classical Bayesian engine, and the neural telemetry shown on
the page is decorative* » ([README.md:280](../../README.md)). Le mode coûte pourtant 12 Bx par
partie. **Non vérifié :** je n'ai pas lu `akinetix_rl_service.py` pour confirmer que le chemin
d'exécution est bien celui du moteur classique — je reporte ici l'aveu du README, pas une lecture du
code.

### CodeManga n'a pas de service de domaine

`grep -rin "codemanga" backend/ --include=*.py -l` rend **4 fichiers** :
[`consumers/codemanga.py`](../../backend/api/animetix/consumers/codemanga.py) (340 lignes),
`consumers/__init__.py`, [`routing.py`](../../backend/api/animetix/routing.py) et
[`sitemaps.py`](../../backend/api/animetix/sitemaps.py). Aucun sous `backend/core/domain/`. Toute la
logique du mode vit dans le consumer WebSocket — contrairement à Undercover, qui a bien son service
de domaine ([`undercover_service.py`](../../backend/core/domain/services/undercover_service.py), 443
lignes). La ligne du README qui les nomme ensemble
([README.md:59](../../README.md)) masque donc deux architectures différentes. Cette recherche ne
couvre que les fichiers `.py` de `backend/` et que la chaîne « codemanga » : un fichier qui
l'appellerait autrement m'aurait échappé.

### En production

Rien, à l'heure où cette note est écrite : la facturation GCP est coupée depuis le 2026-08-03 et
tout renvoie 503 (voir [[infra-gcp-deploiement]] et
[RUNBOOK_BILLING_RESTORE.md](../../docs/RUNBOOK_BILLING_RESTORE.md)). Les modes GPU dépendent en plus
du service `animetix-brain` — voir [[inference]].

## Pièges

**Ne fais pas hériter une vue Bx/GPU de `CpuGameAPIView`.** Elle deviendrait `AllowAny`, donc
`request.user` serait anonyme, donc `deduct_berrix` lèverait — ou pire, ne lèverait pas. La consigne
est dans le docstring de la base
([`base.py:8-11`](../../backend/api/animetix/api/games/base.py)) ; elle y est parce que quelqu'un
allait le faire.

**Débiter avant de travailler coûte de l'argent au joueur quand le backend tombe.** Vision Quest
appelle `deduct_berrix` **avant** le `try` (`vision.py:141-145`), avec un commentaire qui l'assume :
c'est fait pour que la `PaymentRequired` remonte en 402 et ne soit pas avalée en 500. L'effet de bord
est que toute panne postérieure (guardrail, CLIP, réseau) est payée. Le contrat inverse — débiter
après succès — existe ailleurs dans le dépôt et est testé
([`tests/api/test_manga_translate_billing.py`](../../tests/api/test_manga_translate_billing.py)).
Voir [[economie-bx]].

**Un mode sans route HTTP n'est pas un mode mort.** CodeManga et le duel Quiz Who n'apparaissent pas
dans `games_urls.py` : ils sont servis par `routing.py`. Chercher un mode par `grep` dans les URLs
HTTP donne une fausse absence.

**Les routes WebSocket exigent un slash final.** Les **sept** motifs de
[`routing.py:13-21`](../../backend/api/animetix/routing.py) se terminent tous par `/$` — par exemple
`r"ws/undercover/(?P<room_code>\w+)/$"`. Une URL sans slash final ne correspond à aucun motif.
**Non vérifié** au 2026-08-11 : ce que `channels` renvoie alors exactement (constaté « 500 No route
found » en production le 2026-07-05, mais je n'ai pas rejoué le cas ; voir
[[ops/incidents-websocket]]).

**Trois vues montées dans `games_urls.py` ne vivent pas dans le paquet des jeux** :
`CreativeFusionViewSet` et `AchievementViewSet` viennent de
[`api/social/creative.py`](../../backend/api/animetix/api/social/creative.py) et
[`api/social/engagement.py`](../../backend/api/animetix/api/social/engagement.py),
`DailyChallengeDataView` de
[`api/labs/dashboards.py`](../../backend/api/animetix/api/labs/dashboards.py). Inversement, les deux
vues Archetypist vivent dans `api/games/` mais sont montées dans
[`ai_ml_urls.py`](../../backend/api/animetix/urls/domains/ai_ml_urls.py). La frontière fichier ≠ la
frontière URL.

## Voir aussi

- [Design : sélection de question par gain d'information attendu (EIG)](../../docs/specs/2026-08-06-akinetix-eig-selection-design.md)
  — le cœur mathématique d'Akinetix, le seul mode qui ait une spec dédiée.
- [Plan : Akinetix EIG](../../docs/plans/2026-08-06-akinetix-eig-selection-plan.md)
- [Design : mesurer la sélection EIG sur le substrat de production](../../docs/specs/2026-08-09-akinetix-eig-prod-benchmark-design.md)
  et [l'analyse chiffrée qui en est sortie](../../docs/analysis/2026-08-09-akinetix-eig-prod-benchmark.md).
- [Design : sécuriser les endpoints IA](../../docs/plans/2026-07-05-secure-ai-endpoints-design.md)
  — d'où vient la règle « GPU ⇒ login + Bx » — et
  [son plan](../../docs/plans/2026-07-05-secure-ai-endpoints-plan.md), qui détaille le throttling
  effectivement posé.
- [README.md, section « Project Status & Known Limitations »](../../README.md) — la liste des modes
  et labs cassés, tenue à jour et fiable.
- [[economie-bx]] — ce que coûte une partie, et d'où vient la monnaie.
- [[architecture-hexagonale-di]] — pourquoi le mauvais provider de Vision Quest passe les tests.
