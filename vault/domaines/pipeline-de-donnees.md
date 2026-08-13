---
domaine: pipeline-de-donnees
statut: cassé
maj: 2026-08-13
---

# Pipeline de données

## En une phrase

Des scrapers et des travaux d'enrichissement qui remplissent le catalogue, le graphe et les
vecteurs — organisés en jobs Cloud Run planifiés dont plusieurs échouaient chaque nuit sans que
personne ne le voie.

## Pourquoi c'est comme ça

**Le pipeline vit sous `backend/pipeline/`, pas à la racine.** C'est une source d'erreur récurrente
quand on suit une documentation ancienne : `pipeline/` n'existe pas. Le paquet réel contient les
scrapers (`advanced_scrapers.py`, `expert_scrapers.py`, `jikan_enrichment.py`), les
enrichissements (`enrich_db_scraper.py`, `enrich_graph_ai.py`), des sous-paquets par type de média
(`anime/`, `manga/`, `characters/`, `actors/`, `games/`), la couche MLOps (`mlops/`), et un projet
dbt (`dbt_project/`).

**L'ordonnancement est déclaratif.** [`deploy/deployments.yaml`](../../deploy/deployments.yaml)
décrit chaque job Cloud Run : nom, planification cron, mémoire, plafond de relances. Déplanifier se
fait en vidant `schedule`, pas en supprimant le job.

**Chaque étape des workflows nocturnes est enveloppée dans un `try/except`.** L'intention est
qu'une étape en échec ne bloque pas les suivantes. Cette intention a une faille structurelle,
décrite ci-dessous, qui est le fait le plus important du domaine.

## Où ça vit

- [`backend/pipeline/`](../../backend/pipeline/) — les scrapers et enrichissements.
- [`backend/pipeline/mlops/`](../../backend/pipeline/mlops/) — DPO, distillation, métriques
  d'évaluation, jeux de données de fine-tuning.
- [`backend/pipeline/dbt_project/`](../../backend/pipeline/dbt_project/) — `dbt_project.yml`,
  `models/`, `tests/`.
- [`deploy/deployments.yaml`](../../deploy/deployments.yaml) — la table des jobs et de leurs
  planifications.
- [`scripts/deploy/gcp/deploy_jobs.py`](../../scripts/deploy/gcp/deploy_jobs.py) — le déploiement
  des jobs et de leurs déclencheurs Cloud Scheduler.
- [`tests/pipeline_logic/test_pipeline_module_references_exist.py`](../../tests/pipeline_logic/test_pipeline_module_references_exist.py)
  — la garde née de la panne décrite plus bas.

Cartes : [[backend-pipeline]], [[backend-pipeline-mlops]], [[backend-pipeline-manga]],
[[backend-pipeline-anime]], [[backend-pipeline-characters]].

## Ce qui marche vraiment

### Un `try/except` par étape ne protège pas d'un SIGKILL

C'est l'enseignement central, et il invalide une intuition de conception répandue.

`animetix-maintenance-mlops` tourne dans un conteneur de 4 Gio et se fait tuer par l'OOM killer
chaque nuit (`Container terminated on signal 9`) **avant** d'atteindre son étape 8. Sur 30 jours de
logs, ni le message de génération de la carte du monde ni celui de fin de workflow n'apparaissent
une seule fois.

Or les huit étapes sont chacune dans un `try/except`, ce qui donne l'illusion qu'aucune ne peut
bloquer les suivantes. **C'est faux pour un SIGKILL, que rien n'attrape.** Contre l'OOM killer,
**l'ordre des étapes est la seule protection**. La carte du monde est donc passée en étape 0
(commit `c72e3eeb`), et le plafond de relances du job a été mis à `max_retries: 0` — sinon les
quatre tentatives la régénéreraient quatre fois par nuit, à un appel de modèle par communauté.

Conséquence en cascade : le travail fait sur le générateur de carte (algorithme de Louvain) **n'a
jamais tourné en production**. Voir [[graphe-de-connaissances]].

### Un job qui tournait 4 h par nuit sans jamais rien produire

`animetix-data-ingestion` raffinait 3000 personnages par LLM et **n'a jamais abouti une seule
fois**. La cause est minuscule : `refine_characters` sauvegarde tous les 10 personnages dans un
répertoire qu'**aucune étape ne crée** — le `os.makedirs` existe dans `ingest_characters.py`, pas
dans `refine_characters`. D'où un `FileNotFoundError` environ 50 s après le démarrage, avalé par le
`try/except` du workflow, un job qui tourne jusqu'au **délai d'expiration d'une heure**, et Cloud
Run qui relance **3 fois**. Quatre tentatives, quatre heures de GPU, zéro résultat — chaque nuit.

Le job est **déplanifié** (`schedule: ""`, commit `f96d0590`).

**Ne pas le rebrancher avec un simple `makedirs`.** Deux raisons, toutes deux bloquantes : le
chemin est faux d'un niveau (la racine du projet côté backend n'est pas celle où vivent les
données), **et** le disque d'un job Cloud Run est éphémère — rien ne renvoie le résultat vers un
stockage persistant. Il faut d'abord lui donner une destination (GCS ou la base).

### Deux étapes importaient des modules qui n'existent pas dans le dépôt

`mlops.distillation` et `pipeline.mlops.evaluation_metrics_evaluator` étaient importés par deux
étapes du workflow nocturne. Ces modules n'existent pas : les étapes ne pouvaient que journaliser
une trace d'appel, chaque nuit.

**Pourquoi aucun test ne le voyait**, et c'est instructif : `test_pipeline_tasks.py` injectait un
`MagicMock` nommé `distillation` dans `sys.modules`. Le test **fabriquait la dépendance
manquante**, donc il passait exactement dans le cas où la production échouait. La garde ajoutée
(`test_pipeline_module_references_exist.py`) ne demande rien aux mocks : elle lit les imports dans
la source et vérifie le fichier sur le disque. Commit `e8f02555`. Voir [[tests-qualite]].

### L'écriture des vecteurs est un talon depuis le premier commit

`PipelineSyncAdapter.sync_to_vector_db` est une **unique ligne de journalisation** :
[`pipeline_sync_adapter.py:16`](../../backend/adapters/persistence/pipeline_sync_adapter.py) fait
`logger.info(...)` et rien d'autre. Son jumeau `sync_to_graph_db`
([`:18-33`](../../backend/adapters/persistence/pipeline_sync_adapter.py)) est réel, lui : il
importe le client Neo4j et synchronise. C'est **la cause racine du magasin de vecteurs vide** —
détail et conséquences dans [[recherche-rag]].

### Rien de tout ceci n'est déployé

Les correctifs ci-dessus sont au dépôt. La déplanification et le plafond de relances n'existeront
qu'après une exécution de `deploy_jobs.py`, donc après le rétablissement de la facturation GCP.
Piège corrigé au même cycle : `deploy_jobs.py` **sautait** Cloud Scheduler quand `schedule` était
vide, au lieu de supprimer le déclencheur — déplanifier dans le manifeste n'arrêtait donc rien. À
vérifier au premier déploiement. Voir [[infra-gcp-deploiement]].

### Ce qui reste ouvert

L'OOM lui-même n'est pas résolu : il vient de l'étape de **benchmark de régression**, qui construit
l'agent RAG complet dans un conteneur de 4 Gio et se fait tuer 52 s après son démarrage. Il ne
bloque plus rien d'utile, mais le job échoue toujours chaque nuit. Trois options ouvertes : monter
la mémoire, isoler le benchmark dans un job dédié, ou l'abandonner. Dans le même workflow,
`train_expert_model` tente un affinage de modèle **sans GPU** — celui-là ne peut structurellement
pas aboutir.

## Pièges

**Le chemin est `backend/pipeline/`.** Toute documentation qui écrit `pipeline/` est périmée.

**Un `try/except` autour de chaque étape crée une fausse impression d'isolement.** Il n'attrape ni
`SIGKILL`, ni un dépassement de délai imposé par la plateforme. Ordonner les étapes par
importance décroissante est la vraie protection.

**Un job Cloud Run qui échoue est relancé.** Sans `max_retries`, une étape coûteuse est répétée
autant de fois — multipliant la facture d'un travail qui ne produit rien.

**Le disque d'un job est éphémère.** Écrire un résultat sur le disque local d'un job équivaut à
le jeter.

**Une exception avalée plus un délai d'expiration long donnent un job qui « tourne ».** Les
journaux affichaient bien « Raffinement LLM de 3000 personnages » chaque nuit — un compte qui ne
descendait jamais. Lire la progression, pas le démarrage.

## Voir aussi

- [[recherche-rag]] — le talon d'écriture des vecteurs et ses conséquences.
- [[graphe-de-connaissances]] — la carte du monde qui n'a jamais été générée en production.
- [[infra-gcp-deploiement]] — les jobs, leurs planifications, et le coût GPU mesuré.
- [[tests-qualite]] — comment un mock a pu fabriquer une dépendance manquante.
- [Audit des générateurs annexes](../../docs/analysis/2026-07-17-annex-generators-audit.md) — passe
  au crible les générateurs de `backend/pipeline/mlops/ft_dataset/` sur deux critères : un nombre
  émis sans être conditionné par la question, et une sortie identique en masse. C'est la méthode
  qui a servi à assainir le jeu de données du fine-tune (voir [[inference]]).
- Entrée 🟠 du [TODO](../../TODO.md) : le coût GPU et l'état de chaque correctif.
