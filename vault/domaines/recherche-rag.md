---
domaine: recherche-rag
statut: partiel
maj: 2026-08-11
---

# Recherche et RAG

## En une phrase

Chercher une œuvre par le sens plutôt que par le titre, et répondre à une question en allant lire le
catalogue avant de parler — sauf que l'index de vecteurs sur lequel tout cela repose est vide, et
que la moitié du domaine est une machinerie parfaitement construite qui tourne à sec.

## Pourquoi c'est comme ça

**Un seul magasin de vecteurs : PostgreSQL + `pgvector`.** Pas de Chroma, pas de FAISS —
`grep -rn "chromadb\|import faiss\|from faiss" backend/ --include=*.py` ne rend **aucune ligne**. Les
vecteurs vivent dans une table Django ordinaire, `VectorRecord`
([`models/ai_ml.py`](../../backend/api/animetix/models/ai_ml.py)), dont le champ `embedding` est un
`PGVectorField` maison qui vaut `vector` sur PostgreSQL et `text` (JSON) sur SQLite — pour que les
tests tournent sur le même code sans base vectorielle.

**Le `core` ne connaît pas `pipeline`.** [`VectorStorePort`](../../backend/core/ports/vector_store_port.py)
n'a que trois méthodes (`get_embeddings`, `search_by_vector`, `get_collection_count`) et son
docstring dit explicitement pourquoi le port existe : *« afin que le `core` ne dépende pas de la
couche `pipeline`/infrastructure »* ([`:6-10`](../../backend/core/ports/vector_store_port.py)). Un
seul adaptateur traverse la frontière,
[`pg_vector_store_adapter.py`](../../backend/adapters/persistence/pg_vector_store_adapter.py).

**Le contrat le plus important du domaine est écrit dans un docstring, et il parle d'argent.**
[`vector_store_port.py:37-42`](../../backend/core/ports/vector_store_port.py) :

> *« Une liste vide signifie "la requête a tourné et n'a rien trouvé", et UNIQUEMENT ça. Une panne
> (collection injoignable, requête refusée) DOIT lever `InfrastructureError` — jamais rendre `[]`.
> L'appelant facture avant de chercher : une panne rendue comme "aucun résultat" fait payer
> l'utilisateur pour une recherche qui n'a jamais eu lieu, et ne laisse aucune trace dans la
> réponse. »*

Et `get_collection_count` est décrit comme un *« garde-fou avant facturation »*
([`:50-52`](../../backend/core/ports/vector_store_port.py)). Ces deux phrases sont le résidu direct
des deux analyses de juillet, ci-dessous.

**Le RAG agentique est une machine à états, pas une chaîne.**
[`RAGOrchestrator`](../../backend/core/domain/services/rag_orchestrator.py) boucle sur un dictionnaire
`{RAGState: StateProcessor}` jusqu'à `FINALIZE` ou `FAILED`, et dégrade vers `FALLBACK_RAG` quand un
processeur lève. Le dossier compte **15 fichiers d'agent** et **11 de processeur** — deux comptages
distincts : `ls backend/core/domain/services/rag/agents/*.py | wc -l` rend 15 et
`ls backend/core/domain/services/rag/processors/*.py | wc -l` rend 11, `__init__.py` et `base.py`
compris.

**Écarté : le text-to-SQL.** Voir [le design de sa suppression](../../docs/plans/2026-07-05-remove-text-to-sql-design.md).

## Où ça vit

- [`backend/pipeline/vector_client.py`](../../backend/pipeline/vector_client.py) — le client
  pgvector, 589 lignes, avec un singleton de module `vector_manager = PGVectorManager()` à la
  **dernière ligne**.
- [`backend/adapters/persistence/pg_vector_store_adapter.py`](../../backend/adapters/persistence/pg_vector_store_adapter.py)
  — la seule porte entre `core` et `pipeline`.
- [`backend/adapters/persistence/pgvector_repository_adapter.py`](../../backend/adapters/persistence/pgvector_repository_adapter.py)
  — catalogue + recherche + similarité (535 lignes).
- [`backend/core/domain/services/agentic_rag_service.py`](../../backend/core/domain/services/agentic_rag_service.py)
  — le point d'entrée du RAG agentique (et non un fichier de `rag/`).
- [`backend/core/domain/services/rag/`](../../backend/core/domain/services/rag/) — agents,
  processeurs, `video_rag_service.py`, `hybrid_index.py`.
- [`backend/core/domain/services/visual_index.py`](../../backend/core/domain/services/visual_index.py)
  — la recherche par image, et sa notion de « cible » (`work` / `character`).
- [`backend/api/animetix/management/commands/build_visual_index.py`](../../backend/api/animetix/management/commands/build_visual_index.py)
  — le seul constructeur d'index qui lise la vraie base.
- [`backend/core/utils/model_registry.py`](../../backend/core/utils/model_registry.py) — la source
  unique du nom du modèle d'embedding, côté lecture **et** écriture.

Cartes : [[backend-adapters-persistence]], [[backend-core-domain-services-rag]],
[[backend-core-domain-services-rag-agents]], [[backend-core-domain-services-rag-processors]],
[[backend-pipeline]], [[frontend-src-pages-search]].

## Ce qui marche vraiment

### L'index de texte est vide, et il l'est parce que personne ne l'écrit

Le chemin d'écriture censé vectoriser une œuvre à l'enregistrement est **une ligne de log**. Vérifié
en ouvrant le fichier :

```python
def sync_to_vector_db(self, media_type: str, item_id: str, data: Dict):
    logger.info(f"📡 Requesting re-vectorization for {media_type} {item_id}")
```

[`pipeline_sync_adapter.py:15-16`](../../backend/adapters/persistence/pipeline_sync_adapter.py). Son
frère `sync_to_graph_db` juste en dessous ([`:18-33`](../../backend/adapters/persistence/pipeline_sync_adapter.py))
est, lui, une vraie implémentation qui écrit dans Neo4j. La moitié graphe marche, la moitié vecteurs
n'a jamais été écrite.

Le chiffre qui en découle — `VectorRecord.objects.count() == 0` en production contre 44 761
`MediaItem` — vient de [l'analyse du 2026-07-13, en tête de document](../../docs/analysis/2026-07-13-pgvector-consumers.md).
**Non vérifié :** je n'ai pas pu le recompter, la production étant coupée (voir
[[infra-gcp-deploiement]]) ; l'analyse elle-même liste ce recomptage parmi ses angles morts.

### Les deux bugs de facturation que ces analyses ont trouvés sont corrigés

C'est le point où les deux documents de `docs/analysis/` sont **périmés**, et il faut le savoir avant
de les lire. L'analyse du 2026-07-13 résume ainsi son résultat principal :

> *« Two endpoints charge 6 Bx each and return an empty list by construction. […] the user pays,
> sees "enter a description", and has no way to know the search even ran. »*
> ([2026-07-13-pgvector-consumers.md](../../docs/analysis/2026-07-13-pgvector-consumers.md), TL;DR)

Les deux endpoints ont depuis reçu le même garde-fou, et je l'ai lu dans le code :

- **Recherche vidéo** — `VideoRAGSearchView.get` teste `self.video_rag_service.is_available()` et
  renvoie **503** ([`labs/video.py:133-143`](../../backend/api/animetix/api/labs/video.py)) ; le
  `deduct_berrix` est **après**, en [`:145`](../../backend/api/animetix/api/labs/video.py). Le
  commentaire qui précède le test dit la thèse : *« Check BEFORE charging: paying for a search that
  cannot possibly succeed is the bug, not the missing index itself. »*
  `VideoRAGService.is_available()` n'est rien d'autre que
  `repository.get_collection_count("video_temporal") > 0`
  ([`video_rag_service.py:25-35`](../../backend/core/domain/services/rag/video_rag_service.py)).
- **Recherche par image** — `MediaSearchView.post` teste `visual_index_service.is_available(target)`
  et renvoie 503 ([`core/media.py:193-201`](../../backend/api/animetix/api/core/media.py)), **par
  cible** (l'index des œuvres peut exister sans celui des personnages). Mieux : le débit a été
  déplacé **après** l'encodage et la recherche
  ([`media.py:242-246`](../../backend/api/animetix/api/core/media.py)), avec le commentaire qui
  explique le sinistre d'origine — un brain GPU froid facturé puis répondant par un 500 nu.

Donc : le port sait dire « je n'ai rien », les vues savent ne pas facturer une recherche impossible.
La machinerie de sécurité économique du domaine est en place. Ce qui reste absent, c'est le contenu.

### Ce qui est écrit, ce qui ne l'est pas

- **`unified_clip_space` et `character_ccip_space`** (recherche par image) : un constructeur existe
  désormais, [`build_visual_index.py`](../../backend/api/animetix/management/commands/build_visual_index.py),
  et son docstring dit que la source est `MediaItem` — pas les fichiers JSON, « *l'erreur qui a coûté
  la semaine* ». **Non vérifié :** s'il a jamais tourné sur une vraie base. C'est exactement le trou
  que `is_available()` est fait pour rendre visible plutôt que pour combler.
- **`video_temporal`** : le seul writer est `VideoRAGIndexView`, `IsAdminUser`
  ([`labs/video.py:71`](../../backend/api/animetix/api/labs/video.py)), et l'UI présente le mode
  comme indisponible. Le README le range en « Implemented but dormant » : « *the temporal index has
  no production writer; the UI correctly shows it as upcoming* »
  ([README.md:277](../../README.md)).
- **Les collections thématiques de texte** (`anime_thematic`, `manga_thematic`, `character_vibe`…) :
  écrites uniquement par des scripts hors-ligne qui lisent `data/processed/*.json`.
  `ls backend/pipeline/*/vectorize_*.py` en rend **sept** : `vectorize_actors.py`,
  `vectorize_anime.py`, `vectorize_characters.py`, `vectorize_combat.py`,
  `vectorize_vg_characters.py`, `vectorize_games.py`, `vectorize_manga.py`.
  **Aucune commande `MediaItem → vecteur texte`** parmi celles que j'ai
  listées dans `backend/api/animetix/management/commands/` ; `build_visual_index.py` ne fait que des
  vecteurs d'image. Je n'ai pas inspecté les scripts hors de `backend/`.

### Le fait qui change la décision, et qu'on oublie toujours

Les vecteurs de description **ne sont pas seulement vides : ils étaient mauvais.** Le jeu classique et
le duel ont été rebâtis sur `ProximityService` (graphe de recommandations AniList + vocabulaire de
tags pondéré IDF) et **ne touchent plus un seul vecteur**. La raison est dans le docstring de la
méthode démise :

> *« mesuré sur le vrai catalogue, le cosinus des embeddings de description a un plancher de bruit à
> 0,583 entre deux œuvres sans rapport, et il classait Kimetsu plus proche de Death Note que
> Monster. »*
> ([`similarity_service.py:26-32`](../../backend/core/domain/services/similarity_service.py))

Autrement dit : remplir l'index ne ferait revenir aucune fonctionnalité que quelqu'un regrette. C'est
la conclusion explicite de [l'analyse du 2026-07-13](../../docs/analysis/2026-07-13-pgvector-consumers.md) :
un backfill de 44 761 embeddings *« would fix nothing that a user can feel »*.

### Ce qui marche pour de bon

- **Le repli en recherche texte.** `UnifiedRepositoryAdapter.search_media_items` interroge pgvector
  d'abord et, si le résultat est vide, rappelle l'adaptateur Django
  ([`unified_repository_adapter.py:56-66`](../../backend/adapters/persistence/unified_repository_adapter.py)),
  qui fait un `icontains` sur les trois champs de titre trié par popularité
  ([`django_repository_adapter.py:89-97`](../../backend/adapters/persistence/django_repository_adapter.py)).
  Un index vide n'empêche donc pas de chercher une œuvre par son titre. Effet de bord à connaître :
  ce repli se déclenche aussi sur une recherche sémantique légitimement sans résultat.
- **Le nom du modèle d'embedding a une source unique.** Lecteur et écrivain passent tous deux par
  [`model_registry.py`](../../backend/core/utils/model_registry.py) ; le défaut est
  `jinaai/jina-embeddings-v3` (1024 dimensions, chargeable sur CPU), la v4 `Qwen/Qwen3-Embedding-8B`
  étant GPU seulement. La divergence lecteur/écrivain signalée par l'analyse du 2026-07-12 a été
  corrigée — c'est l'analyse du 2026-07-13 qui l'écrit, tableau §0.
- **Le RAG agentique est servi** par une vue SSE, `stream/agentic-rag/`
  ([`ai_ml_urls.py`](../../backend/api/animetix/urls/domains/ai_ml_urls.py)), et il est
  abondamment testé (`tests/core/test_agentic_rag_*.py`, `tests/core/test_rag_state_machine.py`).
  **Non vérifié :** ce qu'il rend réellement en bout de chaîne, faute de production qui réponde.

### En production

Rien ne répond depuis le 2026-08-03 (facturation GCP coupée, voir [[infra-gcp-deploiement]]). Tout
ce qui est écrit ci-dessus décrit le code, pas un service qui tourne.

## Pièges

**Ne pas lire `docs/analysis/2026-07-12-pgvector-empty.md` sans lire celui du 2026-07-13.** Le second
se déclare explicitement `Supersedes:` du premier et démonte trois de ses conclusions centrales dans
un tableau (§0). Et depuis, les deux bugs de facturation que le second désignait ont eux aussi été
corrigés : à ce jour, les deux documents décrivent un état passé.

**Une liste vide n'est pas une panne, et une panne ne doit pas être une liste vide.** C'est le
contrat du port ; le violer coûte de l'argent réel aux utilisateurs, sans laisser la moindre trace.
`PgVectorStoreAdapter.search_by_vector` lève `InfrastructureError`
([`pg_vector_store_adapter.py`](../../backend/adapters/persistence/pg_vector_store_adapter.py)) —
un futur adaptateur doit faire pareil.

**Une panne de comptage ne doit pas être mise en cache.** `get_collection_count` est mis en cache
Redis, mais un échec rend 0 **sans le mémoriser** — sinon une coupure passagère se figerait en
« l'index n'existe pas » pour toute la durée du TTL, et fermerait la recherche à tout le monde.

**Le champ `embedding` n'a pas de dimension déclarée.** `PGVectorField()` est instancié sans
argument dans [`models/ai_ml.py`](../../backend/api/animetix/models/ai_ml.py). Les deux analyses
signalent qu'un index ANN (HNSW/IVFFlat) est impossible sur une colonne `vector` non dimensionnée —
donc toute recherche est un balayage complet. **Non vérifié :** je n'ai pas testé la création d'un
index sur cette colonne.

**`vector_manager` est un singleton de module, pas un provider DI.** Il est importé directement par
une douzaine de modules de `pipeline/` et par plusieurs adaptateurs. Le remplacer dans un test
demande de patcher le module, pas d'overrider un provider — et un `container.override()` ne changera
rien.

## Voir aussi

- [Analyse : pgvector est vide — diagnostic (2026-07-12)](../../docs/analysis/2026-07-12-pgvector-empty.md)
  — le premier diagnostic. **Périmé sur trois points**, voir « Pièges ».
- [Analyse : qui dépend encore de pgvector ? (2026-07-13)](../../docs/analysis/2026-07-13-pgvector-consumers.md)
  — celui qui fait autorité sur la carte des consommateurs. Ses deux constats de facturation sont
  aujourd'hui corrigés en code.
- [Design : boosters cognitifs du RAG + banc d'ablation](../../docs/specs/2026-06-22-rag-cognitive-boosters-ablation-design.md)
  et [son plan](../../docs/plans/2026-06-22-rag-cognitive-boosters-ablation.md).
- [Design : suppression du text-to-SQL](../../docs/plans/2026-07-05-remove-text-to-sql-design.md)
  — l'ancien chemin de recherche, et pourquoi il a été retiré ; le
  [plan de suppression](../../docs/plans/2026-07-05-remove-text-to-sql-plan.md) dit ce qui a
  réellement été démonté.
- [[inference]] — d'où viennent les embeddings et les réponses générées.
- [[economie-bx]] — les 6 Bx que ces recherches débitent, et quand.
- [[graphe-de-connaissances]] — l'autre moitié de la récupération, celle qui, elle, est écrite.
