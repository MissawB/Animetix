---
domaine: manga-suwayomi
statut: partiel
maj: 2026-08-13
---

# Manga & Suwayomi

## En une phrase

Le lecteur de manga du site ne stocke aucune page : il parle à un serveur **Suwayomi** tiers, qui
lui-même parle aux sources de scans — et ce serveur tourne sur la machine du développeur, pas en
production.

## Pourquoi c'est comme ça

**Animetix n'héberge pas de scans.** Toute la lecture passe par
[Suwayomi](https://github.com/Suwayomi/Suwayomi-Server), un serveur auto-hébergé qui gère les
extensions de sources. Le backend s'y connecte en GraphQL
([`suwayomi_adapter.py:92`](../../backend/adapters/persistence/suwayomi_adapter.py)) derrière un
port de domaine, `SuwayomiPort` — donc le cœur ne connaît jamais Suwayomi, seulement l'interface.

Ce choix a une conséquence structurelle qu'il faut avoir en tête avant de lire le reste : **l'état
de Suwayomi est mono-utilisateur**. La bibliothèque, les catégories, les téléchargements et les
trackers appartiennent à *l'instance*, pas à un compte Animetix. Deux utilisateurs du site
partageraient la même bibliothèque. C'est la raison explicitement invoquée dans
[`HISTORY.md:98`](../../docs/HISTORY.md) et [`:101`](../../docs/HISTORY.md) pour avoir **écarté
volontairement** deux chantiers pourtant prêts à coder : la couche trackers de Suwayomi et le CRUD
de catégories.

**Le lecteur garde sa propre progression, séparément.** Plutôt que de dépendre de l'état Suwayomi,
la progression de lecture est persistée côté Animetix, préfixée pour distinguer l'origine
([`manga_progress_service.py:9`](../../backend/core/domain/services/manga_progress_service.py) :
`SUWAYOMI_PREFIX = "suwayomi:"`).

## Où ça vit

- [`backend/adapters/persistence/suwayomi_adapter.py`](../../backend/adapters/persistence/suwayomi_adapter.py)
  — le client GraphQL, seul endroit qui connaît la forme des réponses de Suwayomi.
- [`backend/api/animetix/api/core/suwayomi.py`](../../backend/api/animetix/api/core/suwayomi.py) —
  le proxy HTTP, et le message d'erreur qui s'affiche quand le serveur est absent
  ([`:25-27`](../../backend/api/animetix/api/core/suwayomi.py)).
- [`backend/api/animetix/urls/domains/manga_urls.py`](../../backend/api/animetix/urls/domains/manga_urls.py)
  — les routes. `grep -c "name=" backend/api/animetix/urls/domains/manga_urls.py` rend **43**.
- [`backend/core/config.py:24`](../../backend/core/config.py) — la valeur par défaut de
  `SUWAYOMI_URL`, qui est le fait central de cette note.
- [`frontend/src/features/manga-reader/`](../../frontend/src/features/manga-reader/) — le lecteur,
  découpé en `components/`, `offline/`, `progress/`, `stores/`, `translate/`.
- [`backend/api/animetix/api/labs/manga.py`](../../backend/api/animetix/api/labs/manga.py) — le
  laboratoire manga (segmentation, OCR, traduction), qui est un domaine à part : voir
  [[ghost-labs]].

Cartes : [[frontend-src-features-manga-reader]], [[frontend-src-features-manga-reader-offline]],
[[frontend-src-features-manga-reader-translate]], [[backend-adapters-persistence]],
[[frontend-src-pages-explore-tachidesk]].

## Ce qui marche vraiment

### Suwayomi est injoignable en production, et ce n'est pas un incident

`SUWAYOMI_URL` vaut `http://127.0.0.1:4567` par défaut
([`config.py:24`](../../backend/core/config.py)). La commande
`grep -rn "SUWAYOMI_URL" . --exclude-dir=node_modules --exclude-dir=.venv --exclude-dir=.git
--exclude-dir=vault | grep -v "\.pyc"` rend **16 lignes**, et **aucune n'est une définition de
déploiement**. Elles se répartissent ainsi : la valeur par défaut
([`config.py:24`](../../backend/core/config.py)), [`.env.example:87`](../../.env.example) qui
reprend la même adresse locale, trois lignes de code applicatif (deux lectures de
`settings.SUWAYOMI_URL`, plus le message d'erreur qui cite l'adresse en clair), sept lignes de
tests, deux lignes de [`HISTORY.md`](../../docs/HISTORY.md), et deux lignes appartenant au vault
lui-même (le plan et un brief de tâche). `settings.py` ne mentionne pas la variable :
`grep -n "SUWAYOMI" backend/api/animetix_project/settings.py` ne rend aucune ligne.

Le fait n'est pas seulement déduit de l'absence de configuration — **il est écrit dans un test qui
en dépend**. Le test `test_mirror_is_skipped_for_a_non_suwayomi_manga`
([`test_manga_progress_service.py:202`](../../tests/backend/services/test_manga_progress_service.py))
justifie son garde-fou dans son docstring
([`:205`](../../tests/backend/services/test_manga_progress_service.py)) : « *`SUWAYOMI_URL` pointe sur 127.0.0.1 et n'est jamais surchargé en
production : sans ce garde-fou, chaque tour de page d'un manga MangaDex déclencherait un POST voué
à échouer, plus un WARNING.* » Le code de production est donc écrit en sachant que le serveur est
absent.

Autrement dit : **le conteneur web de Cloud Run pointe sur son propre `localhost:4567`, où rien
n'écoute.** Ce n'est pas une régression, c'est l'état assumé du projet — `HISTORY.md:98` l'écrit
noir sur blanc comme une contrainte de conception (« *Suwayomi est injoignable en prod
(`SUWAYOMI_URL` = `127.0.0.1`)* »).

Conséquence pratique : tout ce qui touche aux **sources de scans** (recherche globale, listes
populaires par extension, pages de chapitre, téléchargements) fonctionne en développement sur la
machine où Suwayomi tourne, et **pas** pour un visiteur du site. Le code le sait et rend une erreur
nommée plutôt qu'un 500 : `{"error": "suwayomi_unreachable"}`
([`suwayomi.py:35`](../../backend/api/animetix/api/core/suwayomi.py)).

**Non vérifié :** je n'ai pas constaté ce comportement en production — la facturation GCP est
coupée depuis le 2026-08-03 et tout renvoie 503 avant d'atteindre le code (voir
[[infra-gcp-deploiement]]). L'affirmation ci-dessus repose sur la configuration lue dans le dépôt,
pas sur une requête réelle.

### Ce qui marche quand même sans Suwayomi

Le catalogue d'Animetix (métadonnées, notes, couvertures) vient de sa propre base, pas de Suwayomi.
Les fiches d'œuvre, la recherche interne et la bibliothèque personnelle ne dépendent donc pas du
serveur de scans. La rupture est localisée à la **lecture** et à la **découverte par source**.

### Le hors-ligne est entièrement côté navigateur

[`frontend/src/features/manga-reader/offline/`](../../frontend/src/features/manga-reader/offline/)
contient 17 fichiers, dont une file de téléchargement (`downloadQueue.ts`, `useDownloadQueue.ts`),
une bibliothèque locale (`offlineLibrary.ts`), une recompression de page (`recompressPage.ts`) et
des préréglages de qualité (`qualityPresets.ts`). Il existe **deux** chemins distincts : la file
locale du navigateur et une file **serveur** (`serverDownloads.ts`, `useServerEnqueue.ts`,
`ServerQueueSection.tsx`) — cette seconde passe par Suwayomi, donc suit le sort décrit plus haut.

### La traduction de page est facturée 20 Bx

Le laboratoire manga débite `FEATURE_BX_COSTS["manga_translate"]`, soit **20 Bx**
([`berrix_economy.py:107`](../../backend/core/domain/services/berrix_economy.py)), au point de
débit [`labs/manga.py:225`](../../backend/api/animetix/api/labs/manga.py). C'est l'un des rares
endroits du dépôt où le contrat « débiter après succès » est explicitement testé
([`tests/api/test_manga_translate_billing.py`](../../tests/api/test_manga_translate_billing.py)) —
contrairement à Vision Quest, qui débite avant (voir [[jeux]]).

Attention toutefois : le README range le Manga Lab parmi les labos **non fonctionnels dans le
navigateur** ([README.md:266](../../README.md)). Le prix est donc celui d'un chemin qu'un
utilisateur n'atteint pas. Voir [[ghost-labs]].

## Pièges

**Ne jamais conclure « la fonctionnalité manga marche » depuis un test local.** Suwayomi tournant
sur le poste de développement, tout le domaine se comporte en local comme s'il était complet. La
seule question qui compte est : *cette route passe-t-elle par `SuwayomiPort` ?* Si oui, elle est
morte pour un visiteur.

**L'état Suwayomi est partagé, pas par utilisateur.** Ajouter une fonctionnalité qui écrit dans la
bibliothèque, les catégories ou les trackers de Suwayomi crée une donnée globale déguisée en donnée
utilisateur. C'est exactement le motif pour lequel deux chantiers ont été abandonnés
([`HISTORY.md:98`](../../docs/HISTORY.md), [`:101`](../../docs/HISTORY.md)).

**Le schéma GraphQL de Suwayomi dérive entre versions.** Les extensions s'installent par
`addExtensionStore` puis `fetchExtensions`, et la forme de `get_pages` a déjà changé (identifiant
de chapitre et pages remontés à la racine). Une montée de version de Suwayomi peut casser
l'adaptateur sans qu'aucun test du dépôt ne le voie, puisque les tests mockent le client.

**Non vérifié :** l'état actuel des extensions installées et le comportement des sources bloquées
par Cloudflare relèvent de l'instance locale, pas du dépôt — voir
[[ops/pieges-environnement-local]].

## Voir aussi

- [Design : format de sauvegarde de la bibliothèque manga](../../docs/specs/2026-08-06-manga-library-backup-format.md)
  — la spec la plus récente de ce domaine.
- Le gestionnaire d'extensions Suwayomi, sa vérification et ses tests :
  [design](../../docs/specs/2026-06-20-suwayomi-extensions-verification-design.md) et
  [plan](../../docs/plans/2026-06-20-suwayomi-extensions-verification-plan.md).
- Le classement et le tri de la bibliothèque :
  [design](../../docs/specs/2026-06-21-library-categorization-design.md) et
  [plan](../../docs/plans/2026-06-21-library-categorization.md). À lire en gardant en tête que le
  CRUD de catégories **de Suwayomi** a, lui, été écarté volontairement — état mono-utilisateur et
  serveur injoignable en production ([`HISTORY.md:101`](../../docs/HISTORY.md)).
- [`docs/HISTORY.md`](../../docs/HISTORY.md) — les deux chantiers écartés et leur raison, aux
  lignes 98 et 101.
- [[ghost-labs]] — le laboratoire manga (OCR, segmentation, traduction), qui est un chemin séparé
  du lecteur.
- [[economie-bx]] — le prix de la traduction et le contrat de débit.
- [[infra-gcp-deploiement]] — pourquoi rien n'est joignable en production aujourd'hui.
