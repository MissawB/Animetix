---
domaine: architecture-hexagonale-di
statut: vivant
maj: 2026-08-11
---

# Architecture hexagonale et injection de dépendances

## En une phrase

La logique métier du projet ne connaît ni Django, ni PostgreSQL, ni aucun fournisseur d'IA : elle
parle à des contrats abstraits, et un seul objet — le conteneur — décide au démarrage quelle
implémentation concrète répond derrière chaque contrat.

## Pourquoi c'est comme ça

**Un port par capacité, pas un port par technologie.** `backend/core/ports/` contient
**32 fichiers**, dont un `__init__.py` vide — soit **31 fichiers de port**
(`ls backend/core/ports/*.py | wc -l` → 32 ; `wc -l backend/core/ports/__init__.py` → 0). Chacun
décrit ce dont le métier a besoin (`VectorStorePort`, `GraphPersistencePort`, `UsagePort`,
`TrackerPort`…), jamais l'outil qui le rend. Le plus gros de loin est
[`inference_port.py`](../../backend/core/ports/inference_port.py), 446 lignes — voir [[inference]].

**Le câblage est déclaratif et découpé en cinq sous-conteneurs.**
[`containers/__init__.py:10-26`](../../backend/api/animetix/containers/__init__.py) compose
`infrastructure`, `persistence`, `inference`, `agentic` et `core`, dans cet ordre de dépendance :
`core` reçoit les quatre autres, `agentic` en reçoit trois, `inference` un seul. Un service du
domaine ne fait jamais `import` d'un adaptateur ; il reçoit l'objet dans son `__init__`.

**Les classes ne sont pas importées au démarrage.** `LazyClass`
([`lazy.py`](../../backend/api/animetix/containers/lazy.py)) garde le couple
`(module, classe)` sous forme de chaînes et n'appelle `importlib.import_module` qu'à la première
instanciation ([`lazy.py:15-21`](../../backend/api/animetix/containers/lazy.py)). Sans ça, démarrer
Django tirerait `torch` et `transformers` pour servir une page de catalogue.

**Un seul namespace d'import, verrouillé par un tripwire qui lève.**
[`backend/__init__.py:7-11`](../../backend/__init__.py) ne contient qu'un `raise ImportError`. Le
même package était autrefois importable sous deux ou trois identités (`animetix` **et**
`backend.api.animetix`, `core` **et** `backend.core`, plus l'alias `src.pipeline`), au point que le
middleware synchronisait ses `contextvars` entre les copies — modèles, signaux et conteneur DI
chargés deux fois. Le raisonnement complet est dans
[le design d'unification du namespace](../../docs/plans/2026-07-05-unify-import-namespace-design.md).
La racine canonique est nue : `animetix`, `animetix_project`, `core`, `adapters`, `pipeline`,
`scripts`.

**Écarté : le service locator dans les vues.** [ARCHITECTURE.md:50](../../docs/ARCHITECTURE.md)
annonce qu'il n'en reste aucun dans la couche de présentation. C'est exact, et c'est le seul
endroit où ça l'est — voir « Ce qui marche vraiment ».

## Où ça vit

- [`backend/api/animetix/containers/`](../../backend/api/animetix/containers/) — les cinq
  sous-conteneurs. C'est le dossier à lire en premier :
  [`core_services.py`](../../backend/api/animetix/containers/core_services.py) (609 lignes),
  [`agentic.py`](../../backend/api/animetix/containers/agentic.py),
  [`persistence.py`](../../backend/api/animetix/containers/persistence.py),
  [`inference.py`](../../backend/api/animetix/containers/inference.py),
  [`infrastructure.py`](../../backend/api/animetix/containers/infrastructure.py).
- [`backend/core/ports/`](../../backend/core/ports/) — les contrats.
- [`backend/core/domain/services/`](../../backend/core/domain/services/) — la logique métier
  (88 fichiers `.py` à la racine du dossier).
- [`backend/api/animetix/apps.py:23-62`](../../backend/api/animetix/apps.py) — la liste `wire()`,
  qui décide quels modules reçoivent l'injection.
- [`tests/api/test_container_wiring_guard.py`](../../tests/api/test_container_wiring_guard.py) — la
  garde qui vérifie que le câblage tient.
- [`tests/test_import_hygiene.py`](../../tests/test_import_hygiene.py) et
  [`tests/test_di_hygiene.py`](../../tests/test_di_hygiene.py) — les deux autres tripwires.

Cartes : [[cablage-di]] (la table complète des providers, régénérée),
[[backend-api-animetix-containers]], [[backend-core-ports]], [[backend-core-domain-services]].

## Ce qui marche vraiment

### Le conteneur, en chiffres

157 providers, répartis ainsi — relevé le 2026-08-11 en instanciant le conteneur :

```bash
PYTHONPATH="backend;backend/api" DJANGO_SETTINGS_MODULE=animetix_project.settings \
BRAIN_API_URL="http://localhost:9999" python -c "
import django; django.setup()
from animetix.containers import Container
for n in ('core','agentic','persistence','inference','infrastructure'):
    print(n, len(dict(getattr(Container,n).providers)))"
```

`core` 81, `agentic` 30, `persistence` 22, `inference` 12, `infrastructure` 12 — **157 au total**.

### Le fichier vide qui n'a jamais gêné personne

`backend/api/animetix/containers.py` existe, **fait 0 octet**, et n'est jamais chargé : le paquet
homonyme `containers/` le masque. Vérifié, pas déduit :

```bash
PYTHONPATH="backend;backend/api" python -c "import importlib.util; \
s=importlib.util.find_spec('animetix.containers'); print(s.origin)"
```

rend `…/backend/api/animetix/containers/__init__.py`. Le fichier est suivi par git depuis le commit
initial et n'a été touché qu'une fois depuis (`git log --format='%h %ad %s' --date=short --
backend/api/animetix/containers.py` rend deux lignes, `efef41e4` 2026-05-29 et `f620c268`
2026-06-18). C'est un résidu inerte : le supprimer ne change rien, le laisser non plus — mais il
piège la lecture, parce qu'un éditeur qui l'ouvre montre un fichier vide là où le lecteur cherche
le câblage.

### L'injection dans les vues : réellement constructeur, réellement complète

`apps.py` câble **40 modules** ([`apps.py:23-62`](../../backend/api/animetix/apps.py)).
**36 modules** de `backend/api/animetix/` utilisent `@inject`
(`grep -rln "@inject" backend/api/ --include=*.py | wc -l` → 36). La différence est vérifiée par
comparaison d'ensembles, pas par soustraction : **aucun module `@inject` n'est absent de la liste**,
et les quatre modules câblés qui n'utilisent pas `@inject` sont `animetix.api.core.accounts`,
`animetix.api.labs.dashboards`, `animetix.api.social` et `animetix.views.common` — câblés par
prudence, sans effet.

La liste est donc correcte **aujourd'hui**, et rien de ce que j'ai trouvé ne la maintient correcte.
`grep -rn "wire(" tests/ --include=*.py` rend **37 lignes**. Seules **9** sont des
`container.wire(...)`, toutes dans `tests/api/games/` — le `conftest.py` et huit fichiers
`test_*.py` — et ce sont des re-câblages locaux à un test, pas une vérification. Les 28 autres sont
des fonctions d'aide nommées `wire`/`_wire` sans aucun rapport avec le conteneur DI (12 lignes dans
`tests/pipeline/mlops/test_merge_lora_weights.py`, 8 dans `tests/pipeline/test_expert_enrichment.py`,
3 dans `tests/adapters/test_s2s_inference.py`, 3 dans les tests de vectorisation, 2 `def _wire():`
dans les tests de jeux). Aucune ne compare `apps.py` à l'ensemble des modules `@inject`. Ce grep ne
couvre que `tests/` et que le mot `wire(` : je ne peux pas exclure qu'une garde existe ailleurs sous
un autre nom.

Le mode de panne d'un oubli est silencieux, et je l'ai reproduit :

```python
@inject
def f(s=Provide[C.svc]): return s
f()                      # sans wire -> Provide[<...Object('LE VRAI SERVICE')...>]
c.wire(modules=[...]); f()  # avec wire -> 'LE VRAI SERVICE'
```

Sans `wire`, la vue reçoit l'objet marqueur `Provide[...]` — pas une erreur au démarrage, un
`AttributeError` au premier appel de méthode, en pleine requête.

### Le service locator est mort dans les vues, vivant partout ailleurs

`grep -rn "get_container()" backend/api/animetix/views/ backend/api/animetix/api/ --include=*.py`
rend **0 ligne** : la promesse d'[ARCHITECTURE.md:50](../../docs/ARCHITECTURE.md) tient.

Mais `grep -rn "get_container()" backend/api/ --include=*.py | wc -l` rend **40 lignes**, toutes hors
de la couche de vue : `tasks/` 11, `creative_tasks.py` 9, les consumers WebSocket 6 lignes dans
5 fichiers (`codemanga`, `duel`, `quizwho` ×2, `speech_to_speech_live`, `undercover`), 5 commandes de
management (`build_visual_index`, `generate_drift_baselines`, `generate_world_map`,
`run_rag_ablation`, `run_red_teaming`), `services/` 3, `admin.py` 2, plus `apps.py`,
`containers/__init__.py`, `context_processors.py` et `signals.py` (1 chacun).

Trois de ces 40 lignes ne sont pas des appels : deux définitions de la fonction
([`containers/__init__.py:32`](../../backend/api/animetix/containers/__init__.py) et son ré-export
[`tasks/__init__.py:6`](../../backend/api/animetix/tasks/__init__.py)) et **un commentaire** —
[`services/__init__.py:29`](../../backend/api/animetix/services/__init__.py), qui dit précisément
« *Legacy bridges removed. Directly use the DI Container (`get_container()`) for all domain
services.* ». Autrement dit : l'hexagone est propre au bord HTTP, et hors de ce bord le conteneur est
assumé comme un registre global. Ce n'est pas une régression, c'est la portée réelle de la décision.

### La garde de câblage : ce qu'elle couvre, et ce qu'elle ne couvre pas

[`test_container_wiring_guard.py`](../../tests/api/test_container_wiring_guard.py) lit l'AST des
sources — elle n'importe **aucun** service — et signale tout provider dont la classe appelle
`self.<x>.<méthode>()` alors que la classe branchée sur `<x>` ne déclare pas `<méthode>`. Sa liste
`KNOWN_BROKEN` est **vide** depuis le 2026-08-10
([`:44-52`](../../tests/api/test_container_wiring_guard.py)), et un second test échoue si on répare
une entrée sans la retirer ([`:267-276`](../../tests/api/test_container_wiring_guard.py)).

Elle ne couvre pas tout, et le chiffre est mesurable. Sur les 157 providers, **130** déclarent leur
cible par un `LazyClass` et **122** se résolvent jusqu'à une classe source (relevé du 2026-08-11, en
appelant `_target` et `_class_node` de la garde elle-même sur chaque provider) :

| sous-conteneur | providers | `LazyClass` | résolus |
| --- | --- | --- | --- |
| `core` | 81 | 76 | 76 |
| `agentic` | 30 | 25 | 17 |
| `persistence` | 22 | 19 | 19 |
| `inference` | 12 | 10 | 10 |
| `infrastructure` | 12 | **0** | **0** |

Les douze providers d'`infrastructure` déclarent leur classe par une chaîne
(`providers.Singleton("core.domain.services.prompt_manager.PromptManager", …)`,
[`infrastructure.py:10-15`](../../backend/api/animetix/containers/infrastructure.py)) et non par
`LazyClass` ; `_target` rend `None` pour eux
([`test_container_wiring_guard.py:86-93`](../../tests/api/test_container_wiring_guard.py)) et ils ne
sont **jamais** inspectés. L'assertion de la garde elle-même ne demande que `resolved > 80`
([`:295`](../../tests/api/test_container_wiring_guard.py)) : la marge réelle est de 122.

Cette garde n'est pas théorique. Elle a été écrite après **cinq** câblages cassés trouvés dans ce
dépôt, tous avec une suite verte — le `git log` de la semaine du 2026-08-10 les liste
(`acc4c68a` labo audio, `3245ae73` services 3D, `15f71f74` `heal_node`, `1b6ec82f` nettoyage de
l'homonyme mort). Le motif était toujours le même : le test remplaçait le service **entier** par un
`MagicMock`, qui répond à n'importe quel nom de méthode.

### La pureté de l'hexagone, mesurée

`grep -rn "import django\|from django" backend/core/domain/ backend/core/ports/` rend **2 lignes**,
sur 156 fichiers `.py` de `core/domain/` :

- [`dpo_feedback_loop.py:17`](../../backend/core/domain/services/dpo_feedback_loop.py) — `import
  django` **à l'intérieur d'une fonction** ;
- [`explore/feed_composer.py:86`](../../backend/core/domain/services/explore/feed_composer.py) —
  `from django.db.models import Q`, également en corps de fonction.

Aucun `import` Django au niveau module dans `core/domain/` ni `core/ports/` sur ce que ce grep
couvre. Il ne couvre pas les imports indirects (un module du domaine qui importerait un adaptateur,
lequel importerait Django) : je ne l'ai pas mesuré.

### Les trois tripwires passent

```bash
python -m pytest tests/test_di_hygiene.py tests/test_import_hygiene.py \
  tests/api/test_container_wiring_guard.py -q
```

→ **6 passed**, en une dizaine de secondes (relevé le 2026-08-11). C'est ce qui justifie le
`statut: vivant` de cette note :
l'architecture n'est pas seulement décrite, elle est vérifiée à chaque exécution de la suite.

## Pièges

**Importer le conteneur sans `BRAIN_API_URL` fait tomber tout Django.**
[`containers/inference.py:35`](../../backend/api/animetix/containers/inference.py) appelle
`validate_inference_config()` **au moment de l'import du module**, et cette fonction lève une
`ConfigurationError` dès que `BRAIN_API_URL` est vide
([`inference_config.py:29-35`](../../backend/core/utils/inference_config.py) et
[`:75-88`](../../backend/core/utils/inference_config.py)). Ce n'est pas conditionné à la production
— c'est inconditionnel. Constaté : un `django.setup()` sans cette variable meurt dans
`admin.autodiscover()` → `animetix/admin.py:6` → `containers/__init__.py:5`. La trace pointe sur
l'admin, la cause est une variable d'environnement absente. Une demi-journée perdue si on cherche un
bug d'admin.

**`reset_override()` détache les sous-conteneurs.** Il vide **toute** la pile d'override d'un
provider ; sur un provider lié par `DependenciesContainer` (l'alias `core.guardrail_service` →
`agentic.guardrail_service`), le lien de sous-conteneur vit lui aussi sur cette pile. Un
`reset_override()` nu le détache et tous les tests suivants qui résolvent par l'alias meurent avec
`Dependency ... is not defined` — casse dépendante de l'ordre, donc visible en CI seulement. Un test
interdit la construction dans tout `tests/`
([`test_di_hygiene.py:17-35`](../../tests/test_di_hygiene.py)). Utiliser
`reset_last_overriding()` ou `with provider.override(...):`.

**Mocker un provider entier ne prouve rien.** C'est la cause racine des cinq câblages cassés
ci-dessus : `provider.override(MagicMock())` fait passer un test sur un service branché sur une
classe qui n'a pas la méthode appelée. Ne remplacer que la dépendance qu'on veut neutraliser
(typiquement `inference.inference_engine`), pour que la **vraie** classe servie par le conteneur
soit instanciée.

**`import backend.quoi_que_ce_soit` lève.** Ce n'est pas une erreur de chemin, c'est un tripwire
volontaire ([`backend/__init__.py`](../../backend/__init__.py)). Le message donne la racine à
utiliser. Deux tests le verrouillent, l'un statique sur `backend/`, `tests/` et `scripts/`, l'autre
à l'exécution ([`test_import_hygiene.py:38-49`](../../tests/test_import_hygiene.py)).

**Ajouter un module `@inject` sans l'inscrire dans `apps.py` ne casse rien au démarrage.** Voir plus
haut : la vue reçoit un objet `Provide[...]`. Le symptôme arrive en production, sur la première
requête, sous forme d'`AttributeError` incompréhensible.

**Ajouter un provider dans `infrastructure.py` le sort du champ de la garde de câblage**, parce que
ce fichier déclare ses classes par chaîne et non par `LazyClass`. Si on veut la couverture, utiliser
`LazyClass` comme les quatre autres sous-conteneurs.

## Voir aussi

- [Design : unifier le namespace d'import](../../docs/plans/2026-07-05-unify-import-namespace-design.md)
  — pourquoi `backend/__init__.py` lève, et ce que la double identité avait cassé.
- [Plan : unifier le namespace d'import](../../docs/plans/2026-07-05-unify-import-namespace-plan.md)
- [DIAGRAMMES.md](../../docs/DIAGRAMMES.md) — les diagrammes d'architecture, à lire à côté
  d'`ARCHITECTURE.md` : ils montrent la forme voulue, cette note dit ce que le câblage fait.
- [ARCHITECTURE.md](../../docs/ARCHITECTURE.md) — la vue d'ensemble annoncée. Sa §4bis (stratégie
  async/sync, les trois « bords » asynchrones) est la partie la plus utile et la plus précise.
- [Design : sécuriser les endpoints IA](../../docs/plans/2026-07-05-secure-ai-endpoints-design.md)
  — la couche d'authentification posée au-dessus de ce câblage.
- [[inference]] — le port le plus lourd du dépôt, et le seul dont la chaîne d'implémentations change
  selon la machine.
- [[cablage-di]] — la table générée de tous les providers, à relire après un renommage.
