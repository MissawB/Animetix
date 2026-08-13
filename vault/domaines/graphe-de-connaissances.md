---
domaine: graphe-de-connaissances
statut: partiel
maj: 2026-08-11
---

# Graphe de connaissances (Neo4j)

## En une phrase

Un second entrepôt, à côté de la base SQL, qui ne stocke pas des fiches mais des **liens** — tel
studio a produit telle œuvre, tel personnage apparaît dans telle saga — pour pouvoir répondre à des
questions que le catalogue relationnel ne sait pas poser.

## Pourquoi c'est comme ça

**Le graphe est la moitié de la récupération qui, elle, a été écrite.** Le chemin jumeau côté
vecteurs est resté un talon de log ; le chemin graphe est une vraie implémentation
([`pipeline_sync_adapter.py:18-33`](../../backend/adapters/persistence/pipeline_sync_adapter.py)) —
voir [[recherche-rag]] pour l'autre moitié.

**Une ontologie fermée, appliquée par liste blanche.** Les labels autorisés sont onze
(`Media`, `Studio`, `Person`, `MicroTag`, `Character`, `CombatEvent`, `Saga`, `FanTheory`, `Entity`,
`User`, `Technique`) et les relations quinze
([`neo4j_client.py:21-51`](../../backend/pipeline/neo4j_client.py)). Le point de cette liste n'est pas
la propreté : c'est que les relations sont **extraites par un LLM**, et qu'un nom de relation venu
d'un modèle est interpolé dans du Cypher. Un nom hors liste retombe sur
`AI_RELATION {type: ...}` — paramétré, donc inoffensif.

**Une lecture est gardée, une écriture ne l'est pas — et c'est voulu.** `execute_read` refuse toute
requête contenant `DELETE`, `DETACH`, `DROP`, `CREATE`, `MERGE`, `SET`, `REMOVE`, `CALL`, `LOAD`,
`CSV`, `PERIODIC`, `COMMIT` ([`neo4j_client.py:426-461`](../../backend/pipeline/neo4j_client.py)).
`execute_query`, juste en dessous ([`:463-474`](../../backend/pipeline/neo4j_client.py)), n'a aucun
garde — c'est par lui que passent les écritures légitimes.

**Une panne de graphe n'est pas une panne de site.** Le driver est une propriété paresseuse : si la
connexion échoue, elle **journalise un avertissement et laisse `_driver` à `None`**
([`neo4j_client.py:61-76`](../../backend/pipeline/neo4j_client.py)), et chaque méthode teste
`if not self.driver` pour rendre une liste vide. Conséquence directe, voir « Pièges ».

**La carte du monde ne se génère jamais dans une requête.** Le partitionnement enchaîne un appel LLM
par communauté ; en production cela renvoyait un 503 après 43 s, si bien que le cache n'était jamais
peuplé et que tout le monde recevait un 202 « generating » à perpétuité. Le constat est écrit dans le
code de la vue elle-même. Son docstring ouvre sur *« **Lecture seule.** La carte se génère hors
requête »* ([`api/graph.py:82`](../../backend/api/animetix/api/graph.py)), et le commentaire de la
branche « cache froid », dix-sept lignes plus bas, referme la règle : *« On ne génère JAMAIS ici. »*
([`api/graph.py:99`](../../backend/api/animetix/api/graph.py)).

## Où ça vit

- [`backend/pipeline/neo4j_client.py`](../../backend/pipeline/neo4j_client.py) — 477 lignes, le
  driver, l'ontologie et toutes les requêtes. Singleton de module `neo4j_manager` à la dernière
  ligne.
- [`backend/pipeline/neo4j_sync.py`](../../backend/pipeline/neo4j_sync.py) — 77 lignes, le
  chargeur en masse depuis les JSON de `backend/data/processed/`.
- [`backend/adapters/persistence/neo4j_graph_adapter.py`](../../backend/adapters/persistence/neo4j_graph_adapter.py)
  — le seul adaptateur de `GraphPersistencePort`, celui que le DI distribue.
- [`backend/core/ports/graph_persistence_port.py`](../../backend/core/ports/graph_persistence_port.py)
  (18 méthodes) et [`graph_database_port.py`](../../backend/core/ports/graph_database_port.py) (5).
- [`backend/api/animetix/api/graph.py`](../../backend/api/animetix/api/graph.py) — les trois vues :
  voisinage, débogueur, carte du monde.
- [`backend/api/animetix/management/commands/generate_world_map.py`](../../backend/api/animetix/management/commands/generate_world_map.py)
  — le générateur de la carte, hors requête.
- [`backend/pipeline/mlops/graph_community_partitioner.py`](../../backend/pipeline/mlops/graph_community_partitioner.py)
  — Louvain, puis repli par label, puis communautés fictives.
- [`backend/core/domain/services/graph_healer_service.py`](../../backend/core/domain/services/graph_healer_service.py)
  — l'audit et la réparation.
- [`frontend/src/pages/graph/LoreWorldMapPage.tsx`](../../frontend/src/pages/graph/LoreWorldMapPage.tsx)
  et [`frontend/src/features/graph/GraphExplorer.tsx`](../../frontend/src/features/graph/GraphExplorer.tsx).

Cartes : [[backend-pipeline]], [[backend-adapters-persistence]], [[backend-core-ports]],
[[frontend-src-features-graph]], [[frontend-src-pages-graph]],
[[backend-core-domain-services-neuro_symbolic]].

## Ce qui marche vraiment

### La carte du monde n'a jamais été régénérée en production

C'est le fait le plus lourd du domaine, et il est mesuré, pas supposé. Le commentaire du workflow de
maintenance le dit mot pour mot :

> *« Mesuré le 2026-08-11 : le job se faisait tuer par l'OOM killer (signal 9, conteneur de 4 Gio)
> avant d'arriver ici, et sur 30 jours de logs ni "Generating the Lore World Map" ni "Daily
> Maintenance Workflow Finished" n'apparaissaient une seule fois — la carte servie par /graph/map/
> n'était donc jamais régénérée. »*
> ([`pipeline_tasks.py:211-215`](../../backend/api/animetix/tasks/pipeline_tasks.py))

La contre-mesure prise le même jour : mettre `generate_world_map` en **étape 0** du workflow,
délibérément, parce que c'est la seule étape dont un utilisateur voit le produit et qu'un
`try/except` ne protège pas d'un `SIGKILL`
([`pipeline_tasks.py:209-222`](../../backend/api/animetix/tasks/pipeline_tasks.py)). L'ordre est
verrouillé par un test
([`tests/pipeline_logic/test_maintenance_workflow_order.py`](../../tests/pipeline_logic/test_maintenance_workflow_order.py)).
Et `max_retries: 0` a été posé sur le job, parce que les trois relances par défaut de Cloud Run
auraient désormais **régénéré la carte quatre fois par nuit** — un appel LLM par communauté à chaque
fois ([`deployments.yaml:87-99`](../../deploy/deployments.yaml)).

**L'OOM lui-même n'est pas corrigé** — le manifeste le dit : *« L'OOM lui-meme reste a corriger. »*
Et le manifeste ne déploie rien tout seul : tant que `deploy_jobs.py` n'a pas été rejoué, ces
correctifs sont inertes (voir [[infra-gcp-deploiement]]).

### Ce qui alimente le graphe est descheduled

Le job qui synchronise le catalogue vers Neo4j, `animetix-data-ingestion`, a un `schedule: ""` —
vide, donc jamais déclenché — depuis le 2026-08-11
([`deployments.yaml:66-86`](../../deploy/deployments.yaml)). La raison n'a rien à voir avec le
graphe : le job brûlait ~4 h de GPU par nuit en ne produisant rien, à cause d'un `FileNotFoundError`
sur `backend/data/processed/` avalé ~50 s après le démarrage. Le commentaire va jusqu'à interdire la
réparation facile : *« NE PAS se contenter d'ajouter un makedirs pour le rebrancher »* — le chemin
est faux d'un niveau et le disque d'un job Cloud Run est éphémère.

Autrement dit : **les deux jobs qui touchent le graphe sont hors service**, l'un déplanifié, l'autre
tué chaque nuit.

### Le graphe est-il peuplé ?

**Non vérifié**, et je ne peux pas le vérifier : aucun compte, aucune fixture, aucun instantané n'est
versionné dans le dépôt, et la production ne répond pas. Ce que le dépôt permet d'affirmer :

- Le chemin d'écriture existe et fonctionne (`sync_to_graph_db`, ci-dessus).
- [L'analyse du 2026-07-12, ligne 44](../../docs/analysis/2026-07-12-pgvector-empty.md) écrit que,
  hors production, « *all 44 763 saves ran the Neo4j sync inline. The hours were Neo4j + logging, not
  embeddings* » — c'est le signal positif le plus fort du dépôt. Le même document, ligne 221, liste
  « *Whether Neo4j prod is actually populated* » parmi ses inconnues.
- La production est au moins **configurée** : `NEO4J_URI` / `USER` / `PASSWORD` sont montés depuis
  Secret Manager pour les jobs Cloud Run
  ([`deploy_jobs.py`](../../scripts/deploy/gcp/deploy_jobs.py)).

Deux pièges de configuration, ceux-là versionnés dans
[`.env.example:25-32`](../../.env.example). D'abord, mot pour mot : « *On Aura, the username is the
INSTANCE ID (e.g. "1254b9b8"), not "neo4j"* ». Ensuite : « *The code reads `NEO4J_USER` (not
`NEO4J_USERNAME`)* », ce que confirme
[`neo4j_client.py:17-19`](../../backend/pipeline/neo4j_client.py). Un test épingle les trois clés du
gabarit ([`tests/backend/test_env_example.py`](../../tests/backend/test_env_example.py)).

### Le bug `get_media_by_id` est réparé, et bien réparé

`GraphHealerService.heal_node` appelait autrefois `repository.get_media_by_id(media_id)` — un nom qui
n'existait sur aucune classe. Aujourd'hui :

- `grep -rn "def get_media_by_id" backend/` ne rend **rien** (code de sortie 1) ;
- la méthode appelle `self.repository.get_media_item(media_type, media_id)`
  ([`graph_healer_service.py:64`](../../backend/core/domain/services/graph_healer_service.py)), et son
  docstring conserve l'histoire ([`:56-62`](../../backend/core/domain/services/graph_healer_service.py)) ;
- la correction n'a pas été un renommage : le port ne sait retrouver un média que par
  `(media_type, external_id)`, donc `media_type` est devenu **obligatoire** et remonte jusqu'à la
  vue, qui refuse un `heal` sans lui
  ([`api/graph.py`](../../backend/api/animetix/api/graph.py)) ;
- `KNOWN_BROKEN` de la garde de câblage est vide depuis le 2026-08-10 — c'était sa dernière entrée
  (voir [[architecture-hexagonale-di]]).

### Les univers synthétiques écrivent hors ontologie

`MultiverseService` interroge `(:Media {is_synthetic: true})-[:BELONGS_TO]->(:Genre)`
([`multiverse_service.py:19`](../../backend/core/domain/services/multiverse_service.py)). Ni `Genre`
ni `BELONGS_TO` ne figurent dans `ALLOWED_LABELS` / `ALLOWED_RELATIONSHIPS`.

Ce n'est pas une lecture orpheline : le writer existe, c'est
[`domain_synthesizer.py:245-292`](../../backend/core/domain/services/domain_synthesizer.py), qui écrit
du Cypher littéral (`MERGE (g:Genre {name: $genre})`, `MERGE (m)-[:BELONGS_TO]->(g)`,
`SET m.is_synthetic = true`) via `execute_query`. Vérifié par
`grep -rn "is_synthetic\|BELONGS_TO" backend/ --include=*.py`, qui rend **13 lignes** — dont les
trois écritures, en `domain_synthesizer.py:249`, `:268` et `:288`. (Les deux motifs pris séparément
rendent 9 et 6 lignes : deux lignes de `multiverse_service.py` portent les deux à la fois, d'où 13 et
non 15.)

La leçon n'est donc pas « il manque un writer », c'est que **la liste blanche ne protège que le
chemin de synchronisation paramétré** ; tout service qui écrit son propre Cypher crée l'ontologie
qu'il veut, en toute légitimité et sans contrôle.

### Ce qui coûte

Une seule route du domaine débite des Bx : `graph/neighbors/`, `IsAuthenticated`,
`FEATURE_BX_COSTS["knowledge_graph"]` = **10 Bx**
([`api/graph.py:41`](../../backend/api/animetix/api/graph.py),
[`berrix_economy.py:100`](../../backend/core/domain/services/berrix_economy.py)). La carte du monde
(`graph/world-map/`) est `AllowAny` et gratuite — elle ne fait que lire un cache.

### APOC

Deux fonctions en dépendent : `get_neighborhood` (`apoc.path.subgraphAll`) dans l'adaptateur, et
`merge_duplicate_entities` (`apoc.refactor.mergeNodes`) dans le healer. Le plugin n'est déclaré que
pour le Neo4j local ([`deploy/docker-compose.yml`](../../deploy/docker-compose.yml),
`NEO4J_PLUGINS=["apoc","gds"]`). **Non vérifié :** ce que l'instance de production expose — Aura
fournit un sous-ensemble d'APOC, et rien dans le dépôt ne dit lequel. Or `get_neighborhood` est
justement la fonction facturée 10 Bx.

## Pièges

**Un graphe injoignable ne lève pas : il rend du vide.** `driver` avale l'échec de connexion et pose
`None` ([`neo4j_client.py:61-76`](../../backend/pipeline/neo4j_client.py)) ; toutes les lectures
rendent alors `[]` et toutes les écritures ne font rien, **silencieusement**. Une page de graphe vide
n'est donc pas la preuve d'un graphe vide : c'est peut-être un mot de passe faux. Le seul moyen de
distinguer les deux est `is_graph_degraded`
([`graph_health.py`](../../backend/core/domain/services/graph_health.py)) ou la commande
[`reconcile_db`](../../backend/api/animetix/management/commands/reconcile_db.py), qui refuse
justement d'annoncer un succès sur un magasin qu'elle a sauté.

**`/graph/map/` est une route du frontend, pas de l'API.** L'endpoint servi par Django est
`/api/v1/graph/world-map/` ([`ai_ml_urls.py`](../../backend/api/animetix/urls/domains/ai_ml_urls.py)).
Chercher `/graph/map/` côté backend ne donne que le sitemap.

**Un 202 n'est pas un tableau.** La vue rend `{"status": "generating"}` avec un code 202 quand le
cache est froid ; le frontend l'a un jour passé tel quel à `.map()` et a crashé en production
(`e?.map is not a function`). Deux garde-fous en sont sortis : la commande **refuse** de mettre en
cache autre chose qu'une liste
([`generate_world_map.py:36-39`](../../backend/api/animetix/management/commands/generate_world_map.py)),
et la page teste `Array.isArray`.

**Le TTL du cache est de sept jours, et c'est délibéré.** `CACHE_TTL_SECONDS = 7 * 24 * 3600`
([`generate_world_map.py:20`](../../backend/api/animetix/management/commands/generate_world_map.py)),
pour qu'un rafraîchissement raté ne vide jamais la page. Corollaire : une carte affichée peut avoir
une semaine, et rien dans l'UI ne le dit.

**En local, écrire le cache depuis une commande peut ne rien faire.** Sans `REDIS_URL`, Django
retombe sur `LocMemCache` ([`settings.py`](../../backend/api/animetix_project/settings.py)) : le
cache est **par processus**, donc `python manage.py generate_world_map` remplirait le cache d'un
processus qui meurt aussitôt, et le serveur ne verrait rien. (Déduit de la configuration, **non
vérifié** par une exécution.)

**`neo4j_sync.py` lit des fichiers JSON, pas PostgreSQL.** Les sources sont
`backend/data/processed/clean_root_animes.json` & co
([`neo4j_sync.py:12-15`](../../backend/pipeline/neo4j_sync.py)), alors que
[COMMANDS.md](../../docs/COMMANDS.md) le présente comme une synchronisation « from PostgreSQL to
Neo4j ». Sur une machine où ces JSON n'existent pas, le script journalise un avertissement et rend
`0` — sans erreur.

## Voir aussi

- Aucune spec ni aucun plan de `docs/` n'est consacré à ce domaine : je n'en ai trouvé aucun dont le
  nom ou le titre porte sur le graphe, Neo4j, la carte du monde ou le neuro-symbolique. Le contenu
  est dispersé dans les références générales ci-dessous. C'est un manque réel, pas un oubli de cette
  note.
- [FULL_GUIDE.md](../../docs/FULL_GUIDE.md) — §3 « Knowledge Graph & GraphRAG » : l'ontologie
  annoncée, la traversée multi-sauts et le résumé de communautés.
- [ARCHITECTURE.md](../../docs/ARCHITECTURE.md) — Neo4j (Aura en production) dans la couche
  persistance.
- [Analyse : pgvector est vide (2026-07-12)](../../docs/analysis/2026-07-12-pgvector-empty.md) —
  contient le contenu Neo4j le plus concret du dossier `docs/`, dont la question ouverte sur la
  population de la base de production.
- [RESEARCH_PAPERS.md](../../docs/RESEARCH_PAPERS.md) — les papiers dont le GraphRAG hiérarchique
  s'inspire.
- [[recherche-rag]] — l'autre moitié de la récupération, celle qui est vide.
- [[infra-gcp-deploiement]] — pourquoi les deux jobs du graphe ne tournent pas, et pourquoi éditer
  `deployments.yaml` n'y change rien.
