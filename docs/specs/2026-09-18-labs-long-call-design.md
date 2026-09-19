# Labs lourds : l'appel long en flux

_2026-09-18. Suite de la sonde des 27 labs en prod (TODO 🟠 « Labs en prod — sondés un par un »)._

## Le problème, mesuré

- Le domaine coupe toute requête à **125 s** : neuf lignes sur neuf de la sonde,
  à 125,0 s, à travers le Worker Cloudflare, quand le serveur mettait 240 à
  300 s. En direct sur run.app : 300 s (le délai du service Cloud Run).
- Un premier chargement de modèle sur le L4 prend des minutes (FLUX : 13 min 38
  depuis gcsfuse ; XTTS, profondeur, VLM vidéo : plusieurs minutes chacun), et
  le bail GPU fait attendre les autres capacités pendant ce temps.
- Résultat : sur animetix.xyz, aucun lab lourd ne peut rendre son résultat au
  premier essai après une veille, et un travail coupé côté client continue côté
  serveur — jusqu'à facturer (contrefactuel, 10 Bx après un 504).

## Ce qu'on fait

**Un appel long en flux.** La vue lourde garde son code (contrôle du solde
avant, travail, débit après). Un enveloppeur `long_call` sur son `post` :

1. Si le client n'annonce pas `Accept: text/event-stream`, rien ne change : la
   vue répond en JSON, sous un budget de temps de `LAB_REQUEST_BUDGET_S`
   (110 s, la coupure du domaine) — c'est le chemin de la sonde et des outils.
2. Sinon, la vue s'exécute dans un fil d'un `ThreadPoolExecutor` de module,
   sous un budget `LONG_CALL_BUDGET_S` (840 s, sous les 900 s du service), et
   la réponse est un flux SSE (`text/event-stream`, `Cache-Control: no-cache`,
   `X-Accel-Buffering: no`) qui émet :
   - `: open` tout de suite (les en-têtes partent, Cloudflare ne verra jamais
     un délai d'origine) ;
   - `: keepalive` toutes les 10 s tant que le fil travaille ;
   - un seul événement final `event: result` /
     `data: {"status": <code HTTP>, "body": <corps JSON>}`.
3. Le générateur est **asynchrone** (`async def`, sondage du `Future` à la
   seconde) : sous ASGI, Django consomme un itérateur synchrone d'un bloc
   (`list()`), ce qui annulerait le flux. Sous le client de test synchrone,
   Django rabat l'itérateur asynchrone en liste, ce qui suffit aux tests.
4. Dans le fil : une exception DRF (`APIException`, dont le 402 de
   `ensure_berrix`) passe par `self.handle_exception` comme le ferait
   `dispatch` ; toute autre exception donne `{"status": 500, "body":
   {"error": "Internal server error"}}` et un `logger.exception`. Les
   connexions base du fil sont fermées en `finally`.
5. Budget imbriqué : `request_budget()` sans argument **hérite** d'une échéance
   déjà posée (ToT, débat, contrefactuel posent la leur ; sous l'appel long
   c'est celle de l'enveloppeur qui compte). Un budget explicite ne peut que
   raccourcir.

**Côté client**, `apiClient(url, { long: true })` pose `Accept:
text/event-stream`, lit le flux, ignore les commentaires, et reconstruit un
`Response` réel à partir de l'événement final (`new Response(JSON, {status})`)
pour rejoindre le chemin existant : erreurs typées (`code`, `message`, toast),
`animetix:charged` sur succès. Un flux qui se termine sans `result` est une
erreur réseau. Une réponse qui n'est pas un flux (401, 402, 429 levés avant la
vue) suit le chemin normal.

**Les délais** suivent : `timeoutSeconds` du service web 300 → 900 (manifeste
Knative, au déploiement) ; `BRAIN_HEAVY_TIMEOUT_S` 240 → 840 par défaut (borné
par le budget de la requête, donc 110 s en JSON, 840 s en flux ; les jobs, sans
budget, gardent 840).

## Périmètre

Vues enveloppées (12) : manga `clean` et `translate`, `voice-cloning`, `s2s`,
`soundscape`, `spatial/depth`, `spatial/generate-3d`, `spatial/cinematic`,
`video/fatezero`, `labs/tot`, `cognition/counterfactual`,
`cognition/debate-arena`. Sites d'appel front passés en `long: true` : les
pages de ces labs et `translatePage.ts` du lecteur (le S2S de la page passe
par WebSocket, pas par la route REST).

Hors périmètre, décisions à part : le bail GPU du brain (300 s d'attente, image
à reconstruire), FLUX résident ou lu autrement que par gcsfuse, manga-voice
(Cloud Workflow jamais déployé), la reprise après fermeture d'onglet (approche
« tâches + interrogation », possible plus tard sur la même base).

## Ce qui reste vrai, et ce qu'on ne promet pas

- Fermer l'onglet abandonne le résultat ; le travail continue et peut débiter,
  comme aujourd'hui. Dit dans le TODO, pas caché.
- Un fil par appel long : `LONG_CALL_WORKERS` (8) par instance ; au-delà, l'appel
  attend en file, en émettant ses battements.
- La sonde (`prod_probe.py`) reste en JSON et voit donc la coupure du domaine :
  pour mesurer le flux, elle demandera `text/event-stream`.

## Tests

- `tests/api/test_long_call.py` : JSON sans en-tête `Accept` (inchangé, budget
  110) ; flux avec `Accept` (en-têtes, `: open`, `result` avec le statut et le
  corps de la vue) ; statut 503 de la vue transporté tel quel ; 402 de
  `ensure_berrix` transporté ; exception nue → 500 dans le flux ; budget
  imbriqué hérité.
- `frontend/src/utils/__tests__/apiClient.test.ts` : `long: true` pose
  l'en-tête, reconstruit le succès (données, `animetix:charged`) et l'erreur
  (`status`, `code`, `message`, toast) ; réponse non-flux inchangée ; flux sans
  `result` = erreur.

## Déploiement

Build web, manifeste candidate avec `timeoutSeconds: 900`, test du flux sur
l'URL `candidate---…` puis à travers le domaine (une ligne lourde de la sonde
en mode flux, brain réveillé), bascule.
