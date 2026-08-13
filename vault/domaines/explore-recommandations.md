---
domaine: explore-recommandations
statut: partiel
maj: 2026-08-13
---

# Explore & recommandations

## En une phrase

La page d'accueil de découverte assemble un fil personnalisé en essayant plusieurs sources l'une
après l'autre, et retombe sur le catalogue brut quand les sources riches ne répondent pas.

## Pourquoi c'est comme ça

**Le fil est une cascade de replis, pas une recommandation unique.** Le docstring de la vue le dit
en toutes lettres : « *Feed personnalisé IA de la page Explorer (cascade de fallback)* »
([`explore.py:12`](../../backend/api/animetix/api/explore.py)). C'est la même philosophie que le
moteur d'inférence (voir [[inference]]) : plusieurs sources ordonnées, la première qui répond gagne,
et la dernière est toujours une source qui ne peut pas échouer.

**La composition est un service de domaine, pas une vue.** `FeedComposer`
([`core/domain/services/explore/feed_composer.py`](../../backend/core/domain/services/explore/feed_composer.py))
reçoit deux dépendances au conteneur — `catalog_service` et `persistence.graph_persistence_port`
([`core_services.py:148-152`](../../backend/api/animetix/containers/core_services.py)) — donc le
catalogue relationnel **et** le graphe de connaissances. C'est déclaré en `providers.Factory`, pas
en `Singleton` : une instance neuve par requête.

**Toute la page est publique.** Les trois vues du fichier portent
`permission_classes = [permissions.AllowAny]`
([`:14`](../../backend/api/animetix/api/explore.py),
[`:32`](../../backend/api/animetix/api/explore.py),
[`:74`](../../backend/api/animetix/api/explore.py)). La découverte n'exige donc pas de compte —
cohérent avec la règle du projet, qui ne réserve l'authentification qu'aux chemins GPU/Bx (voir
[[jeux]]).

## Où ça vit

- [`backend/api/animetix/api/explore.py`](../../backend/api/animetix/api/explore.py) — 133 lignes,
  trois vues : `MediaExploreView` ([`:11`](../../backend/api/animetix/api/explore.py)),
  `SeichijunreiMapView` ([`:30`](../../backend/api/animetix/api/explore.py)) et `MarketWikiView`
  ([`:72`](../../backend/api/animetix/api/explore.py)).
- [`backend/core/domain/services/explore/feed_composer.py`](../../backend/core/domain/services/explore/feed_composer.py)
  — le seul fichier du paquet `explore/` côté domaine, avec son `__init__.py`.
- [`backend/api/animetix/containers/core_services.py:148`](../../backend/api/animetix/containers/core_services.py)
  — le câblage du composeur.
- [`frontend/src/features/explore/`](../../frontend/src/features/explore/) et
  [`frontend/src/pages/explore/`](../../frontend/src/pages/explore/), qui contient aussi le
  sous-arbre `tachidesk/` — la découverte par sources de scans, qui relève de [[manga-suwayomi]].

Cartes : [[frontend-src-features-explore-services]], [[frontend-src-pages-explore]],
[[frontend-src-pages-explore-tachidesk]], [[backend-core-domain-services-explore]].

## Ce qui marche vraiment

### Le fil dépend du graphe, qui dépend d'un job qui n'a jamais tourné

`FeedComposer` reçoit `graph_persistence_port` en plus du catalogue. Or le graphe de connaissances
de production n'est pas dans l'état que le code suppose : le job nocturne censé enrichir la carte
du monde se faisait tuer par l'OOM killer **avant** d'atteindre son étape de génération, et sur
30 jours de logs l'étape n'apparaît pas une seule fois (voir [[graphe-de-connaissances]] et
[[infra-gcp-deploiement]]).

C'est précisément le cas que la cascade de replis rend invisible : si la branche graphe ne rend
rien, le fil retombe sur le catalogue et l'utilisateur voit une page qui marche. **Non vérifié :**
je n'ai pas lu `feed_composer.py` ligne à ligne, donc je ne peux pas dire quelle proportion du fil
vient du graphe en conditions normales, ni quelle branche est atteinte en pratique. Ce qui est
établi : les deux dépendances sont câblées, et l'une des deux est alimentée par un job qui
n'aboutit pas.

### Un `except Exception` avale tout et rend 500

`MediaExploreView.get` entoure l'appel au composeur d'un `try` / `except Exception` très large
([`:19-27`](../../backend/api/animetix/api/explore.py)). L'exception est journalisée
(`logger.exception`) puis convertie en `500` avec un message générique. C'est défendable pour une
page publique — mieux vaut une erreur propre qu'une trace exposée — mais cela signifie que
**n'importe quelle défaillance d'une branche de la cascade se présente identiquement**, du graphe
injoignable à une erreur de programmation dans le composeur. Le diagnostic passe obligatoirement par
les logs, jamais par la réponse HTTP. C'est le même motif que la production sous coupure de
facturation, où seule la lecture des logs distingue les causes (voir [[infra-gcp-deploiement]]).

### La carte des lieux de pèlerinage est une requête sur des métadonnées JSON

`SeichijunreiMapView` filtre `MediaItem.objects.filter(metadata__has_key=
"real_locations_pilgrimage")` ([`:39-41`](../../backend/api/animetix/api/explore.py)), avec un
commentaire précisant que c'est supporté par le `JSONField` de Django sur SQLite comme sur
Postgres. La fonctionnalité ne dépend donc ni du graphe ni des vecteurs : elle marche exactement
dans la mesure où la clé a été peuplée à l'ingestion. **Non vérifié :** je n'ai pas mesuré combien
d'œuvres portent cette clé en base.

### Les favoris ne concernent que les mangas

La route de bascule contient le type en dur dans son chemin :
`media/Manga/<str:media_id>/favorite/`
([`manga_urls.py:123-125`](../../backend/api/animetix/urls/domains/manga_urls.py)), et la liste
associée est `media/favorites/` ([`:118-120`](../../backend/api/animetix/urls/domains/manga_urls.py)).
Il n'existe pas d'équivalent pour les animes, films ou jeux : mettre en favori une œuvre d'un autre
type n'a pas de route backend. La fonctionnalité est donc structurellement partielle, pas
temporairement cassée.

### En production

Rien à la date de cette note : la facturation GCP est coupée depuis le 2026-08-03 et toute requête
s'arrête avant l'application (voir [[infra-gcp-deploiement]]).

## Pièges

**Une page Explore qui s'affiche ne prouve pas que ses sources riches répondent.** C'est l'effet
recherché d'une cascade de replis, et c'est aussi son coût : la dégradation est silencieuse.
Vérifier une branche demande de lire les logs ou d'instrumenter le composeur, jamais de regarder la
page.

**`providers.Factory`, pas `Singleton`.** Le composeur est reconstruit à chaque requête. Y mettre
un cache d'instance ou un état accumulé n'aurait aucun effet — l'état doit vivre dans le
`catalog_service` ou le port de persistance. Voir [[architecture-hexagonale-di]].

**Le sous-arbre `pages/explore/tachidesk/` n'appartient pas à ce domaine.** Il pilote la découverte
par sources de scans, donc dépend d'un serveur Suwayomi injoignable en production. Confondre les
deux mène à conclure que « la découverte est cassée » alors que seule la moitié Suwayomi l'est. Voir
[[manga-suwayomi]].

**La recherche n'est pas la découverte.** Les endpoints de recherche ont leur propre validation
allégée pour des raisons de latence — un garde-fou complet y coûtait plusieurs secondes par frappe.
Ne pas rapatrier la validation lourde sur ces chemins. Voir [[garde-fous-moderation]].

## Voir aussi

- [[graphe-de-connaissances]] — la seconde source du fil, et pourquoi elle est pauvre en production.
- [[recherche-rag]] — la recherche sémantique, distincte du fil de découverte.
- [[manga-suwayomi]] — la découverte par sources de scans.
- [[garde-fous-moderation]] — pourquoi la validation des requêtes de recherche est allégée.
- [[architecture-hexagonale-di]] — `Factory` contre `Singleton`, et le câblage du composeur.
