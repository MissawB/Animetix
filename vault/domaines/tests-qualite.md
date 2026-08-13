---
domaine: tests-qualite
statut: vivant
maj: 2026-08-13
---

# Tests & qualité

## En une phrase

Environ cinq cents fichiers de test rangés par couche architecturale, dont les plus utiles ne
testent pas du comportement mais interdisent des motifs — et dont l'histoire récente est une suite
de cas où la suite était verte pendant que la production échouait.

## Pourquoi c'est comme ça

**Le rangement suit les couches, pas les modules.** `tests/core/` pour le cœur hexagonal,
`tests/adapters/` pour les adaptateurs, `tests/api/` pour les endpoints DRF et les consumers,
`tests/backend/` pour le projet Django transverse, `tests/pipeline/` pour l'ingestion. La
convention est écrite et justifiée dans [`tests/README.md`](../../tests/README.md).

Le README précise un point qui évite une erreur courante : ce rangement est **une convention de
lisibilité, pas une contrainte technique**. `pytest.ini` fixe `testpaths = tests`, donc tout est
découvert quel que soit le sous-dossier.

**Le `pythonpath` est triple.** `pytest.ini` déclare `.`, `backend` et `backend/api`. C'est ce qui
explique la forme des imports du backend (`from core.utils...`, `from animetix.models...`) et le
fait qu'un module sous `backend/api/` soit importable sous **deux** noms. Voir
[[architecture-hexagonale-di]].

**Un instantané de `sys.modules` est restauré après chaque test.**
[`tests/conftest.py:107-168`](../../tests/conftest.py) prend un instantané complet avant le test et
défait tout ajout ou remplacement après. La raison est qu'un test qui injecte un faux module dans
`sys.modules` contaminerait tous les suivants. Une liste `_unpurgeable`
([`:145`](../../tests/conftest.py)) exempte les modules qu'on ne peut pas décharger sans casse.

## Où ça vit

- [`pytest.ini`](../../pytest.ini) — découverte, `pythonpath`, marqueurs (`integration`, `gpu`),
  `--reuse-db`.
- [`tests/README.md`](../../tests/README.md) — la convention de rangement, avec sa table.
- [`tests/conftest.py`](../../tests/conftest.py) — les fixtures autouse, dont la purge de
  `sys.modules`.
- [`tests/security/`](../../tests/security/) — cinq interdictions de motif (voir
  [[securite-conformite]]).
- [`tests/test_di_hygiene.py`](../../tests/test_di_hygiene.py) et
  [`tests/test_import_hygiene.py`](../../tests/test_import_hygiene.py) — les gardes d'hygiène.
- [`tests/api/test_container_wiring_guard.py`](../../tests/api/test_container_wiring_guard.py) —
  la garde statique de câblage DI.
- [`tests/pipeline_logic/test_pipeline_module_references_exist.py`](../../tests/pipeline_logic/test_pipeline_module_references_exist.py)
  — la garde qui lit les imports dans la source, sans rien demander aux mocks.
- [`tests/scripts/test_vault_links.py`](../../tests/scripts/test_vault_links.py) — la garde de ce
  vault.

Volume : `find tests -name "test_*.py" | wc -l` rend **507**.

## Ce qui marche vraiment

### Les meilleures gardes du dépôt sont des interdictions

Trois exemples, tous nés d'une panne réelle :

- **`test_di_hygiene.py`** interdit `provider.reset_override()` dans les tests. Son docstring
  explique pourquoi : `reset_override()` vide **toute** la pile de surcharge du provider ; sur un
  provider lié à un `DependenciesContainer`, la liaison du sous-container vit sur cette pile, donc
  un `reset_override()` nu la détache et chaque test ultérieur meurt en `Dependency ... is not
  defined`. Panne dépendante de l'ordre, donc visible seulement en CI — constatée le 2026-07-10.
  Le remède est nommé : `reset_last_overriding()` dans un `finally`, ou mieux
  `with provider.override(...)`.
- **`test_container_wiring_guard.py`** vérifie statiquement que chaque provider est branché sur une
  classe qui a bien les méthodes appelées. Son `KNOWN_BROKEN` est aujourd'hui **vide**.
- **`test_pipeline_module_references_exist.py`** lit les imports dans la source et vérifie le
  fichier sur le disque, **sans rien demander aux mocks**.

### La suite a été verte pendant des semaines de panne, trois fois

C'est le fait central de ce domaine, et il est mieux documenté que la plupart des succès :

| Panne | Pourquoi la suite ne la voyait pas |
| --- | --- |
| Cinq services branchés sur une classe sans les méthodes appelées ; **toutes** leurs requêtes levaient | Les tests remplaçaient le service **entier** par un `MagicMock`, qui accepte n'importe quel nom de méthode et n'importe quel argument nommé |
| Deux étapes du job nocturne importaient des modules absents du dépôt | `test_pipeline_tasks.py` injectait un `MagicMock` nommé `distillation` dans `sys.modules` — il **fabriquait la dépendance manquante**, donc passait précisément dans le cas où la production échouait |
| Le lecteur de mémoire épisodique / les chemins vectoriels rendaient des dicts là où la base rend des chaînes | Les faux rendaient des dicts, masquant que Django désactive le décodage `jsonb` de psycopg2 et qu'un curseur SQL brut reçoit une `str` |

Le motif commun n'est pas « il manquait un test ». C'est **le mock qui fabrique la réalité qu'il
devrait constater**. Les parades adoptées : `MagicMock(spec=LePort)`, qui refuse tout nom absent du
port ; et les gardes qui lisent la source plutôt que d'interroger un double.

### Ce que les gardes ne voient pas

La garde de câblage inspecte les appels `self.<attribut>.<méthode>()` **à l'intérieur des classes
de service**. Elle ne voit donc ni les appels depuis une **vue** (sur un paramètre résolu par
`Provide[...]`), ni ceux depuis un **consumer** WebSocket. C'est exactement par là que sont passés
les deux premiers cas connus, et c'est le trou par lequel Vision Quest reste cassé — détail dans
[[jeux]] et [[ghost-labs]].

Autre angle mort : un **constructeur permissif** (`self.x = x or y`) ne lève pas à la construction.
La garde passe, la panne apparaît au premier appel.

### Une baseline rouge, connue et hors périmètre

`tests/scripts/test_deploy_jobs.py::test_deploy_jobs_main` échoue sur `main` **avant toute
modification** : il attend 35 appels `gcloud` et en compte 38. Le commit `c72e3eeb` a ajouté la
suppression des déclencheurs Cloud Scheduler sans mettre à jour l'assertion. C'est la baseline à
connaître avant de conclure qu'on a cassé quelque chose.

### Les tests unitaires font de vrais appels réseau

Un audit du 2026-08-09 a relevé **305** appels réseau réels partis d'une exécution de la suite
unitaire, et — c'est le point contre-intuitif — **aucun test n'en dépendait** : zéro échec hors
ligne. Poser un garde global coûte cependant cher en temps d'exécution, à cause de politiques de
reprise avec attente, donc l'ordre correct est : nettoyer d'abord, verrouiller ensuite.
**Non vérifié au 2026-08-13 :** je n'ai pas rejoué cet audit sur la base actuelle. Voir
[[ops/pieges-environnement-local]].

## Pièges

**Ne jamais mocker un service entier.** `MagicMock(spec=LePort)`. Un `MagicMock` nu valide
n'importe quel appel, y compris ceux qui n'existent pas.

**Surcharger le conteneur au niveau instance ne couvre pas les appels au niveau classe.** Plusieurs
tests du dépôt croient mocker et laissent partir de vrais appels.

**`waitFor(mock appelé)` côté frontend ne prouve rien.** L'assertion réussit au premier essai
synchrone, donc les assertions suivantes tournent sur le rendu d'**avant** la réponse. Les tests
d'état vide et de silence écrits ainsi sont vides de sens. Vérifier par mutation.

**La purge de `sys.modules` casse la réimportation des paquets ML.** Le garde autouse décharge
`torch` et consorts après le premier POST Django ; un fichier de test suivant peut planter à la
réimportation. Bissecter **par paires de fichiers**, et corriger via `_unpurgeable`.

**Lancer black et mypy depuis `.venv-tools/`, jamais `.venv/`** — ce dernier épingle un `pathspec`
incompatible.

**Après une fusion, relancer le balayage large.** Restreindre l'exécution aux fichiers visés a déjà
masqué une régression pendant trois jours.

## Voir aussi

- [`tests/README.md`](../../tests/README.md) — la convention de rangement.
- [Design : extension de la couverture du frontend](../../docs/specs/2026-06-23-frontend-coverage-design.md)
  — le versant vitest, dont les pièges propres sont décrits dans [[frontend-design-system]].
- [`scripts/README.md`](../../scripts/README.md) — les scripts du dépôt, dont ceux que
  `tests/scripts/` couvre.
- [[architecture-hexagonale-di]] — la garde de câblage et ses limites.
- [[securite-conformite]] — les cinq interdictions de motif.
- [[ghost-labs]] — le cas le plus complet de « suite verte, production cassée ».
- [[ops/pieges-environnement-local]] — les pièges propres à ce poste.
