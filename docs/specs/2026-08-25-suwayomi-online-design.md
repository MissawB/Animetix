# Suwayomi en ligne — design

Date : 2026-08-25
Statut : validé en séance, prêt pour le plan d'implémentation

## 1. Problème

Les fonctionnalités Suwayomi (explorateur Tachidesk, lecteur manga, extensions,
file de téléchargement, recherche globale) ne fonctionnent qu'en local. En
production elles sont toutes mortes, silencieusement.

Constat vérifié le 2026-08-25 :

- `SUWAYOMI_URL` vaut `http://127.0.0.1:4567` par défaut
  (`backend/core/config.py`) et **n'est définie nulle part** sur le service
  Cloud Run `animetix-web`.
- Aucun script de `scripts/deploy/gcp/` ne provisionne Suwayomi.
- Un seul service tourne en europe-west9 : `animetix-web`.

Conséquence : les 13 routes `explore/suwayomi/*`, le proxy d'images, l'import,
les chapitres, les pages et les téléchargements renvoient 503 en ligne.

## 2. Décisions cadrantes

Prises en séance, elles fixent tout le reste :

| Sujet | Décision |
| --- | --- |
| Portée | Lecture pour tous, écriture réservée au propriétaire (staff) |
| Hébergement | VM GCE `e2-small`, europe-west9, disque persistant |
| État initial | Instance vierge, provisionnée par script idempotent |
| Disponibilité | Réveil à la demande, extinction sur inactivité |

## 3. Risque de faisabilité (bloquant, à lever en phase 0)

Suwayomi scrute des sites agrégateurs, dont beaucoup sont derrière Cloudflare
et bloquent bien plus agressivement les IP datacenter que les IP résidentielles.
AnimeSama est **déjà** bloqué depuis le poste local. Depuis GCP, la proportion
de sources exploitables est inconnue.

Ce risque est levé par une sonde jetable **avant** toute plomberie (§11). Si
trop peu de sources survivent, le design est abandonné au profit d'un tunnel
depuis le poste local, et rien n'a été construit pour rien.

Note complémentaire, non technique : héberger le scraper côté serveur associe
l'activité à une IP GCP, au domaine `animetix.xyz` et au compte AdSense
correspondant. C'est une décision assumée par le propriétaire du projet.

## 4. Topologie & réseau

### Instance

- Nom : `animetix-suwayomi`, zone `europe-west9-a`, type `e2-small` (2 Go).
- Debian 12, disque persistant 20 Go pour le répertoire de données Tachidesk.
- Deux conteneurs :
  - Suwayomi (`ghcr.io/suwayomi/tachidesk`) sur `127.0.0.1:4568` ;
  - Caddy sur `:4567`, reverse-proxy vers Suwayomi.

Caddy n'est pas décoratif : son journal d'accès est le signal d'inactivité qui
pilote l'extinction (§5). Suwayomi seul n'expose pas ce signal de façon fiable.

Option laissée ouverte : `e2-medium` (4 Go) si 2 Go s'avèrent trop justes pour
la JVM. La machine dormant la plupart du temps, l'écart de coût réel est
marginal ; c'est un seul drapeau du script de déploiement.

### Adressage

- **Adresse interne statique** réservée dans le sous-réseau `default` de
  europe-west9, dont la plage est `10.200.0.0/20` (vérifié). Statique parce
  qu'elle doit rester valable pendant que l'instance est éteinte,
  `SUWAYOMI_URL` étant figée dans la configuration Cloud Run.
- Le DNS interne de Compute n'est **pas** utilisé : Cloud Run en Direct VPC
  egress ne le résout pas de façon garantie.
- Sur `animetix-web` : `SUWAYOMI_URL=http://<ip-interne>:4567` et
  `SUWAYOMI_PASSWORD` monté depuis Secret Manager.

### Ce qui existe déjà et n'est pas modifié

- `animetix-web` utilise Direct VPC egress (`network-interfaces` sur
  `default`/`default`, `private-ranges-only`) — aucun connecteur facturé.
- La règle `default-allow-internal` couvre `10.128.0.0/9`, qui contient
  `10.200.0.0/20` : le trafic Cloud Run → VM sur le 4567 passe sans nouvelle
  règle d'autorisation.
- Le garde-fou SSRF du proxy d'images accepte déjà une cible interne
  (`allow_internal=True`).

### Sortie Internet et pare-feu

La VM a besoin d'une **IP externe éphémère** pour atteindre les sources et le
dépôt d'extensions Keiyoushi. Cloud NAT est écarté : ~32 $/mois de passerelle
fixe, facturée même machine éteinte, soit plus cher que la VM. L'IP éphémère
n'est facturée que pendant que la machine tourne.

Mais le VPC porte `default-allow-ssh` et `default-allow-rdp` ouvertes en
`0.0.0.0/0` (priorité 65534). Avec une IP publique, la VM serait exposée.
Trois règles sur le tag réseau `suwayomi` :

| Priorité | Sens | Source | Action |
| --- | --- | --- | --- |
| 900 | ingress | `10.200.0.0/20` | allow `tcp:4567` |
| 900 | ingress | `35.235.240.0/20` (IAP) | allow `tcp:22` |
| 1000 | ingress | `0.0.0.0/0` | **deny all** |

Les priorités basses gagnent : le refus large couvre les règles par défaut à
65534, les deux autorisations ciblées passent devant. Administration par IAP
uniquement, jamais par SSH public.

### Coût

- Instance `TERMINATED` : disque seul, ~2,5 $/mois.
- Instance `RUNNING` : ~0,022 $/h.
- Le coût réel dépend directement de la mise en cache des images (§7).

## 5. Cycle de vie

Deux mécanismes indépendants et volontairement découplés : le réveil a besoin
de Django, l'extinction a besoin de savoir ce que fait Suwayomi.

### Réveil (Django)

Nouveau port `ComputeLifecyclePort` (`backend/core/ports/`) avec deux
implémentations :

- `GceLifecycleAdapter` — production ;
- `NullLifecycleAdapter` — **défaut**, comportement local strictement
  identique à aujourd'hui, et aucun appel à l'API Compute à l'import.

Câblage dans `backend/api/animetix/containers/persistence.py`, à côté du
`suwayomi_adapter` déjà déclaré en Singleton.

Quand une vue attrape `SuwayomiUnavailableError`, elle appelle
`lifecycle.ensure_awake()`, qui lit le statut de l'instance via l'API Compute :

| Statut Compute | Action | État renvoyé |
| --- | --- | --- |
| `TERMINATED` | `instances.start` (sans attendre l'opération) | `starting` |
| `PROVISIONING` / `STAGING` | aucune | `starting` |
| `STOPPING` | aucune (redémarrage impossible) | `starting`, `Retry-After` allongé |
| `RUNNING`, `lastStartTimestamp` < 3 min | aucune | `starting` |
| `RUNNING`, `lastStartTimestamp` ≥ 3 min | aucune | `unreachable` |

`ensure_awake()` ne bloque jamais la requête : `instances.start` rend une
opération longue, on ne s'y accroche pas. L'appel est plafonné à 5 s.

**Ruée simultanée** : plusieurs instances Cloud Run peuvent appeler
`ensure_awake` en parallèle. Aucun verrou n'est posé — délibérément. Un verrou
serait pourtant possible : `REDIS_URL` est bien monté sur `animetix-web`
(Upstash, via Secret Manager), donc le cache Django est partagé entre instances
et non local. Mais un verrou introduit un mode de panne qui n'existe pas
autrement : un verrou périmé, pris par une instance Cloud Run tuée en cours de
route, bloquerait tous les réveils suivants jusqu'à expiration.

L'état consulté est donc le **statut réel de la VM**, qui est déjà partagé,
déjà autoritaire, et impossible à laisser dans un état incohérent. Un `start`
sur une machine déjà démarrée échoue proprement ; l'erreur est avalée et l'état
renvoyé est `starting`. Le pire cas d'une course est un appel d'API redondant.

**Droit de réveil** : le démarrage à froid exige un compte authentifié. Un
visiteur anonyme reçoit `state: "asleep"` sans déclencher de démarrage. Une
fois la machine debout, la lecture anonyme fonctionne normalement.
Contrepartie assumée : un anonyme arrivant sur l'explorateur pendant que tout
dort ne voit rien tant qu'aucun compte connecté n'a réveillé le service.

### Extinction (VM)

Caddy journalise chaque requête relayée. Un timer systemd (toutes les 2 min)
appelle un script qui **refuse** d'éteindre dans quatre cas :

1. dernière requête datant de moins de 20 minutes ;
2. file de téléchargement Suwayomi non vide (interrogée en GraphQL) ;
3. machine démarrée depuis moins de 5 minutes (sinon un réveil pourrait
   s'éteindre avant l'arrivée de la première requête) ;
4. *a contrario*, plafond dur : au-delà de 6 heures d'affilée, extinction
   inconditionnelle — garde-fou contre une file de téléchargement énorme qui
   maintiendrait la facture ouverte indéfiniment.

Sinon `shutdown -h now`, l'instance repasse en `TERMINATED`.

**La décision d'éteindre est écrite en Python, pas en bash.** Le timer systemd
n'appelle qu'un script dont la fonction de décision — `(âge de la dernière
requête, taille de la file, uptime) → éteindre ou non` — est pure et testée
dans la suite pytest du dépôt. Le script est versionné et injecté par le
`startup-script` : une VM reconstruite est identique à l'ancienne.

Tolérance connue : Caddy peut tamponner son journal quelques secondes. Sans
effet contre une fenêtre de 20 minutes ; noté pour éviter la surprise.

### Comportement observable

- Premier accès tout éteint : 40 à 90 s, avec écran d'attente et reprises.
- Navigation ensuite : instantanée.
- Un lecteur restant 25 min sur un chapitre déjà chargé peut voir la machine
  s'endormir ; la page suivante déclenche un réveil. C'est le prix du modèle
  retenu, et il est visible pour l'utilisateur.

## 6. Provisionnement & image

Le dépôt n'utilise pas Terraform : le motif est un script Python idempotent
enveloppant `gcloud`, avec les modes `--check` / `--dry-run` / `--apply`
(cf. `scripts/deploy/gcp/bootstrap_infra.py`). Il est repris tel quel.

### `scripts/deploy/gcp/deploy_suwayomi.py`

Provisionne l'adresse interne statique, les trois règles de pare-feu, et
l'instance avec son disque et son `startup-script`. Création seule, jamais de
suppression, jamais de valeur de secret passée en argument. Le mode `--check`
sert de diagnostic : il énumère les ressources manquantes et sort en erreur.

### `deploy/suwayomi/`

Contient `docker-compose.yml`, `Caddyfile`, le script de veille Python, et
`extensions.json` (liste déclarée des extensions). Ces fichiers sont poussés
vers `gs://animetix-deploy-assets/suwayomi/`, bucket déjà utilisé par le
déploiement web. Le `startup-script` en métadonnées reste minuscule :
synchroniser depuis le bucket, puis `docker compose up -d`. Changer la
configuration = renvoyer les fichiers + redémarrer, sans reconstruire la VM.

Le compte de service de la VM a un accès en lecture à ce préfixe de bucket.

### Auto-provisionnement de l'état Suwayomi

Au premier démarrage, après `docker compose up`, le script d'amorçage attend
que Suwayomi réponde puis rejoue la séquence faite à la main en local :
`addExtensionStore` (dépôt Keiyoushi) → `fetchExtensions` → installation de
chaque paquet listé dans `extensions.json`.

L'opération est idempotente mais gardée par un fichier témoin sur le disque
persistant : sans ça elle s'exécuterait à chaque réveil et allongerait le
démarrage pour rien. Le même script reste appelable à la demande via IAP pour
ajouter une extension (l'ajouter à `extensions.json`, relancer). Perte du
disque = un redémarrage reconstruit tout.

### Authentification

Aucun changement de backend. L'adaptateur et le proxy d'images attachent déjà
`Authorization: Bearer <SUWAYOMI_PASSWORD>` dès que la variable est renseignée.
Il suffit de la placer dans Secret Manager et de la monter sur `animetix-web` :
**Caddy** vérifie l'égalité de cet en-tête et le retire avant de relayer.

Ce contrôle est délibérément porté par Caddy plutôt que par l'authentification
native de Suwayomi : `SUWAYOMI_PASSWORD` est vide dans `.env.example` et vaut
`None` par défaut, donc ce chemin de code n'a très probablement jamais tourné.
Activer un mode d'authentification jamais exercé au moment de la mise en ligne
empilerait deux inconnues. L'isolement réseau reste le contrôle principal ;
ceci est une seconde barrière.

### Déploiement : manuel, explicitement

`deploy-to-prod` ne construit que l'image web. C'est précisément ce qui a rendu
le brain indéployable pendant des semaines avec une CI verte. La VM Suwayomi
n'est **pas** branchée sur la CI, et `docs/COMMANDS.md` doit le dire
explicitement : le déploiement est manuel, par script, et un `git push` vert ne
dit rien de son état. Seule la variable `SUWAYOMI_URL` sur `animetix-web` passe
par le pipeline — et une mise à jour de variable réutilise l'image existante,
donc la vérification se fait en direct, pas au vert.

## 7. Contrat d'API & front

### Permissions

Les permissions actuelles ne tiennent pas en ligne. `SuwayomiDownloadsView.post`
et `SuwayomiDownloadsStopView.post` sont en `AllowAny` : un anonyme pourrait
remplir ou arrêter la file. `extensions/action/` en `IsAuthenticated` laisse
n'importe quel compte désinstaller une extension **pour tout le monde**,
Suwayomi étant mono-utilisateur.

| Route | Aujourd'hui | En ligne |
| --- | --- | --- |
| sources, filters, search, last-page, seek-letter, manga-details, manga-chapters, extensions (GET) | AllowAny / lecture libre | inchangé |
| proxy d'images | AllowAny + 120/m par IP | inchangé + `Cache-Control` |
| `import/` | IsAuthenticated | inchangé |
| `downloads` GET | AllowAny | inchangé |
| **`downloads` POST** | AllowAny | `IsAdminUser` |
| **`downloads/stop` POST** | AllowAny | `IsAdminUser` |
| **`extensions/action` POST** | IsAuthenticated | `IsAdminUser` |

`IsAdminUser` = `is_staff`. Le propriétaire étant superutilisateur, son flux
local ne change pas. Les tests existants sur ces vues doivent être ajustés, et
le front doit **masquer** ces commandes aux non-staff plutôt que les afficher
pour renvoyer un 403.

### Endpoint d'état

`GET /api/v1/explore/suwayomi/status/` → `{state, retry_after}`, `AllowAny`,
lecture seule, **sans effet de bord** : consulter l'état ne réveille jamais la
machine. `POST` sur la même route, `IsAuthenticated`, pour un bouton
« Réveiller le serveur manga » — sans lui, un utilisateur connecté tombant sur
une page en veille n'a aucun geste évident.

Cet endpoint existe surtout pour le lecteur : les pages arrivent par des
balises `<img>` vers le proxy, et une `<img>` ne peut pas lire un corps JSON.
Le lecteur consulte donc l'état pour afficher le même message que le reste de
l'application.

### Forme de la réponse 503

`{"error": "suwayomi_unreachable", "state": "starting"|"asleep"|"unreachable",
"message": …}` plus un en-tête `Retry-After`. La forme existante est étendue,
pas remplacée : le helper front en place ne lit que `status === 503` et
`message`, et continue donc de fonctionner.

### Front

1. `apiClient` accroche `state` et `retryAfter` sur l'erreur levée. Il attache
   déjà `status` et lit déjà un champ métier (`maintenance`) dans le corps d'un
   503 : ce précédent est suivi plutôt qu'une forme nouvelle.
2. `suwayomiWake.ts`, voisin de `suwayomiErrorMessage.ts`, extrait l'état. La
   signature de `suwayomiErrorMessage` n'est **pas** modifiée : ses trois
   appelants et leurs tests restent valides.
3. `useSuwayomiWakeRetry(error, reload)` relance le chargement tant que l'état
   vaut `starting`, plafonné à ~8 tentatives sur ~2 min 30, puis abandonne avec
   un message franc. Une roue qui tourne indéfiniment est un mensonge.
4. Un composant d'avis partagé, trois textes : « le serveur démarre, environ
   une minute » (`starting`) ; « le serveur est en veille — connecte-toi pour
   le démarrer » (anonyme + `asleep`) ; l'erreur générique actuelle
   (`unreachable`).

### Mise en cache des images

Le proxy renvoie aujourd'hui le contenu sans aucun en-tête de cache. En ligne,
chaque relecture d'un chapitre refait transiter ~20 images par Cloud Run :
egress facturé, et requêtes qui maintiennent la VM éveillée ou la réveillent
pour rien.

Une page de manga est immuable →
`Cache-Control: public, max-age=604800, immutable`. Le navigateur **et** le
Worker Cloudflare qui sert `animetix.xyz` travaillent alors pour nous. Ces
images ne dépendent d'aucun utilisateur : un cache partagé ne divulgue rien.

C'est trois lignes, et c'est ce qui décide si le modèle de réveil à la demande
coûte ~3 $/mois ou ~15 $/mois.

## 8. Configuration

Nouvelles clés, à ajouter à `backend/core/config.py` et `.env.example`. Toutes
ont un défaut qui reproduit le comportement local actuel : ne rien définir en
local ne change rien.

| Clé | Défaut | Rôle |
| --- | --- | --- |
| `SUWAYOMI_LIFECYCLE` | `null` | `null` ou `gce` — sélectionne l'implémentation du port |
| `SUWAYOMI_GCE_PROJECT` | `None` | projet de l'instance (`animetix`) |
| `SUWAYOMI_GCE_ZONE` | `None` | `europe-west9-a` |
| `SUWAYOMI_GCE_INSTANCE` | `None` | `animetix-suwayomi` |
| `SUWAYOMI_BOOT_GRACE_SECONDS` | `180` | fenêtre `RUNNING` pendant laquelle un silence vaut `starting` |
| `SUWAYOMI_RETRY_AFTER_SECONDS` | `15` | valeur de l'en-tête `Retry-After` |
| `SUWAYOMI_IMAGE_CACHE_SECONDS` | `604800` | `max-age` du proxy d'images |

Clés existantes réutilisées : `SUWAYOMI_URL` (pointée sur l'IP interne en prod)
et `SUWAYOMI_PASSWORD` (montée depuis Secret Manager, vérifiée par Caddy).

Côté VM, dans `deploy/suwayomi/` : `IDLE_TIMEOUT_MINUTES` (20),
`MIN_UPTIME_MINUTES` (5), `MAX_AWAKE_HOURS` (6).

En production, `SUWAYOMI_LIFECYCLE=gce` exige que le compte de service de
`animetix-web` (`836616987676-compute@developer.gserviceaccount.com`) porte
`compute.instances.get` et `compute.instances.start` sur cette instance. Le
liage est posé au niveau de l'instance, pas du projet.

## 9. Découpage des unités

| Unité | Rôle | Dépend de |
| --- | --- | --- |
| `ComputeLifecyclePort` | contrat « quel est l'état, réveille » | rien |
| `GceLifecycleAdapter` | implémentation Compute | API Compute |
| `NullLifecycleAdapter` | défaut local, no-op | rien |
| `suwayomi_status` (vue) | expose l'état, réveille sur POST authentifié | port |
| décision d'extinction (Python, sur VM) | fonction pure | rien |
| `deploy_suwayomi.py` | infrastructure idempotente | gcloud |
| provisionnement extensions | état Suwayomi reproductible | GraphQL Suwayomi |
| `suwayomiWake.ts` + hook | état et reprise côté front | `apiClient` |

L'adaptateur Suwayomi existant n'est pas modifié : il continue de lever
`SuwayomiUnavailableError`, et c'est la couche vue qui interroge le cycle de
vie. Le port de cycle de vie ignore tout de Suwayomi ; l'adaptateur Suwayomi
ignore tout de GCE.

## 10. Tests

Contrainte : **zéro appel réseau réel ajouté**. L'audit du 2026-08-09 a compté
305 appels sortants dans la suite unitaire sans qu'aucun test ne le détecte ;
on n'en ajoute pas un. `NullLifecycleAdapter` étant le défaut, l'import ne
touche jamais l'API Compute.

- **Adaptateur de cycle de vie** : client Compute factice, table statut → état,
  avec les deux branches `RUNNING` + `lastStartTimestamp` récent / ancien.
- **Vues** : erreur de transport → 503 portant `state` et `Retry-After` ;
  anonyme vs authentifié, en **affirmant que `instances.start` n'est pas
  appelé** pour l'anonyme. Surcharge DI fine — uniquement le fournisseur visé,
  `.reset()` du Singleton, assertion d'identité. Pas de `MagicMock()` sur un
  provider entier : ce motif a laissé quatre services labs planter avec une
  suite verte.
- **Permissions** : pour chacune des trois routes resserrées — anonyme refusé,
  utilisateur ordinaire refusé, staff accepté. Le test le plus important du
  lot : la régression correspondante est parfaitement silencieuse.
- **Décision d'extinction** : table sur les quatre cas de refus + le plafond de
  6 h.
- **Proxy d'images** : assertion que `Cache-Control` est présent sur un 200.
- **Front** : parseur d'état, puis hook de reprise — en affirmant le **rendu
  obtenu après résolution**, pas « le mock a été appelé », et en vérifiant le
  test par mutation (neutraliser la reprise doit le faire échouer).

**Piège de CI** : la route `/status/` change le schéma OpenAPI. Régénérer
`schema.yaml` via `sync_api.py`, qui force SQLite — le régénérer autrement
produit des bornes int32 au lieu des int64 attendus et le garde de fraîcheur
échoue en boucle.

## 11. Phase 0 — sonde jetable (point de décision)

Avant toute plomberie : allumer la VM à la main, installer les sources
réellement utilisées, et mesurer depuis l'IP GCP europe-west9 ce qui répond —
sources, recherche, fiche, chapitres, pages.

Sortie attendue : une liste « ce qui marche / ce qui est bloqué », pas du code.
Tout ce qui est construit à cette étape est jetable.

**Point de décision** : si trop peu de sources survivent, le design est
abandonné au profit d'un tunnel depuis le poste local. On ne poursuit pas par
inertie.

## 12. Vérification en production

Pas un `/health` : ce dépôt s'est déjà fait piéger deux fois par une sonde
répondant « en ligne » pendant que le service était mort.

`verify_suwayomi.py` parcourt la vraie chaîne fonctionnelle avec un verdict par
étape : sources → recherche sur une source réelle → fiche → chapitres → pages →
récupération effective d'une image.

Trois mesures s'y ajoutent, et ce sont elles qui valident le modèle choisi :

1. temps de démarrage à froid réel, de l'instance éteinte au premier 200 ;
2. la VM **se rendort vraiment** — attendre au-delà de la fenêtre d'inactivité
   et vérifier le statut `TERMINATED` ;
3. elle ne se rendort **pas** pendant qu'un téléchargement tourne.

La deuxième est la seule preuve que le coût annoncé est le coût réel. C'est
exactement la vérification que personne ne fait et qui réapparaît en facture :
le job nocturne qui a brûlé quatre heures de GPU par nuit pendant des semaines
n'a pas échoué autrement.

## 13. Hors périmètre

- Une instance Suwayomi par utilisateur (Suwayomi est mono-utilisateur ; le
  coût et la complexité seraient hors de proportion).
- Toute modification de l'adaptateur Suwayomi existant au-delà du câblage.
- Le branchement de la VM sur la CI.
- La refonte de la limite de débit du proxy d'images (120/m par IP), conservée
  telle quelle.
