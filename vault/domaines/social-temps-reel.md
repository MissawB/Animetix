---
domaine: social-temps-reel
statut: partiel
maj: 2026-08-13
---

# Social & temps réel

## En une phrase

Tout ce qui se passe à plusieurs et en direct — salons de jeu, duels, clubs, notifications —
passe par des WebSockets Django Channels, un transport entièrement séparé de l'API HTTP.

## Pourquoi c'est comme ça

**Deux transports, deux mondes.** L'API REST sert le contenu ; Channels sert l'interaction
synchrone. Un mode de jeu en salon n'a donc **aucune** route HTTP — il n'existe que dans
[`routing.py`](../../backend/api/animetix/routing.py). Chercher une fonctionnalité temps réel par
`grep` dans les URLs HTTP donne une fausse absence (voir [[jeux]]).

**Le routage est minuscule et exhaustif**, ce qui est une bonne nouvelle : sept motifs, lisibles
d'un coup d'œil. `grep -c 're_path(r"' backend/api/animetix/routing.py` rend **7**.

> Attention si tu reproduis ce compte : `grep -c 're_path'` rend **8**, parce que la ligne
> `from django.urls import re_path` matche aussi. C'est le motif avec parenthèse et guillemet qui
> compte les routes.

| Route | Consumer |
| --- | --- |
| `ws/undercover/<room_code>/` | `UndercoverConsumer` |
| `ws/codemanga/<room_code>/` | `CodeMangaConsumer` |
| `ws/quizwho/<room_code>/` | `QuizWhoConsumer` |
| `ws/notifications/` | `NotificationConsumer` |
| `ws/duel/<lobby_id>/` | `DuelConsumer` |
| `ws/club/<club_id>/` | `ClubConsumer` |
| `ws/labs/s2s/live/` | `SpeechToSpeechLiveConsumer` |

Sept routes pour sept consumers : `ls backend/api/animetix/consumers/*.py | grep -vE
'__init__|base' | wc -l` rend **7**. Il n'y a donc ni consumer orphelin, ni route sans consumer.
`base.py` porte le comportement commun et n'est pas monté directement.

**Le temps réel n'est pas réservé aux jeux.** Deux des sept routes ne servent aucun mode de jeu :
les notifications et les clubs. Et une troisième, `ws/labs/s2s/live/`, appartient aux laboratoires
(voix en direct) — voir [[ghost-labs]].

## Où ça vit

- [`backend/api/animetix/routing.py`](../../backend/api/animetix/routing.py) — les sept routes, en
  entier. C'est le fichier à lire en premier.
- [`backend/api/animetix/consumers/`](../../backend/api/animetix/consumers/) — un fichier par
  consumer, plus [`base.py`](../../backend/api/animetix/consumers/base.py).
- [`backend/api/animetix/api/social/`](../../backend/api/animetix/api/social/) — le versant
  HTTP du social (profils, clubs, succès). **757 lignes**, l'un des deux fichiers de vues qui
  dépassent le seuil de 500 lignes appliqué au frontend.
- [`backend/api/animetix/urls/domains/social_urls.py`](../../backend/api/animetix/urls/domains/social_urls.py)
  — `grep -c "name=" …` rend **31**.
- [`frontend/src/features/social/`](../../frontend/src/features/social/) — composants, hooks,
  routes, services et types du versant client.

Cartes : [[backend-api-animetix-consumers]], [[frontend-src-features-social-components]],
[[frontend-src-features-social-hooks]], [[frontend-src-pages-social]].

## Ce qui marche vraiment

### La barre oblique finale n'est pas une convention, c'est une condition

Les sept motifs de [`routing.py:14-20`](../../backend/api/animetix/routing.py) se terminent tous
par `/$` — par exemple `r"ws/undercover/(?P<room_code>\w+)/$"`. Une URL de connexion sans slash
final ne correspond à **aucun** motif, et Channels ne « corrige » pas l'URL comme Django le fait
en HTTP avec `APPEND_SLASH`.

C'est un piège vécu : une panne de production du 2026-07-05 s'est manifestée par un 500
« No route found » sur la poignée de main WebSocket. **Non vérifié au 2026-08-13 :** je n'ai pas
rejoué le cas, donc je ne peux pas certifier la forme exacte de la réponse renvoyée aujourd'hui
par cette version de `channels` ; ce qui est certain et lisible dans le fichier, c'est que le
motif exige le slash. Détail de l'incident dans [[ops/incidents-websocket]].

### Le WebSocket a déjà été cassé par une dépendance manquante

La même période a révélé que `channels_redis` était absent de `requirements`, ce qui empêchait la
couche de canaux de fonctionner en production alors que tout marchait en local. Le symptôme était
un échec de poignée de main, pas une erreur d'import visible. C'est le motif général de ce dépôt :
**une dépendance de production absente se manifeste comme une panne fonctionnelle, pas comme un
crash au démarrage** — voir [[infra-gcp-deploiement]].

### Un robinet à monnaie sur le versant HTTP

Ce n'est pas du temps réel, mais c'est dans ce fichier, donc c'est ici qu'un lecteur le trouvera.
`ProfileViewSet.refill_quota` ([`social/profile_wallet.py:35`](../../backend/api/animetix/api/social/profile_wallet.py))
crédite **1000 Bx par requête POST**. Ses seules protections sont `IsAuthenticated`
([`:33`](../../backend/api/animetix/api/social/profile_wallet.py)) et les throttles DRF par défaut :
`ProfileViewSet` déclare `permission_classes` et pas de `throttle_classes`
([`social/profiles.py:26`](../../backend/api/animetix/api/social/profiles.py)), et la chaîne « refill » n'apparaît que
**deux fois** dans son module (`grep -c "refill" backend/api/animetix/api/social/profile_wallet.py`), soit le
décorateur et le nom de la méthode — **il n'y a donc aucune logique de cooldown**.

L'action est câblée sur un bouton de
[`PricingPage.tsx:23`](../../frontend/src/pages/billing/PricingPage.tsx) et publiée dans le
contrat OpenAPI ([`api.d.ts:3668`](../../frontend/src/types/api.d.ts)). Détail chiffré et
conséquences dans [[economie-bx]].

### En production

Rien ne tourne à la date de cette note : la facturation GCP est coupée depuis le 2026-08-03 et
toutes les requêtes, HTTP comme WebSocket, s'arrêtent avant d'atteindre l'application. Voir
[[infra-gcp-deploiement]].

## Pièges

**Une route WebSocket se teste avec `curl.exe`, pas `curl`, sous PowerShell.** `curl` y est un
alias d'`Invoke-WebRequest`, qui ne sait pas faire de poignée de main WebSocket et rend une erreur
trompeuse.

**Un consumer n'est pas couvert par la garde de câblage DI.** Cette garde inspecte les appels
`self.<attribut>.<méthode>()` dans les classes de service
([`test_container_wiring_guard.py`](../../tests/api/test_container_wiring_guard.py)) ; un consumer
qui résout un service et appelle une méthode absente lève à l'exécution sans qu'aucun test statique
ne le voie. C'est exactement par là qu'est passée la panne du laboratoire voix — voir
[[ghost-labs]] et [[architecture-hexagonale-di]].

**`social.py` fait 757 lignes et mélange deux responsabilités.** Le fichier porte à la fois des
vues sociales et des vues montées ailleurs (par exemple `CreativeFusionViewSet` et
`AchievementViewSet`, montées dans `games_urls.py` — voir [[jeux]]). La frontière fichier ≠ la
frontière URL.

## Voir aussi

- [[jeux]] — les quatre modes en salon, et pourquoi ils n'ont pas de route HTTP.
- [[ghost-labs]] — la septième route WebSocket, la voix en direct.
- [[economie-bx]] — `refill_quota` et le second robinet.
- [[architecture-hexagonale-di]] — ce que la garde de câblage voit et ne voit pas.
- [`docs/plans/2026-07-05-secure-ai-endpoints-design.md`](../../docs/plans/2026-07-05-secure-ai-endpoints-design.md)
  — la règle « GPU ⇒ login + Bx », qui s'applique aussi au consumer de voix en direct.
