# Ce qui tourne vraiment en prod

> Ce parcours **n'introduit aucun fait**. Il rassemble les sections « Ce qui marche vraiment » des
> 17 notes de domaine et leur `statut` déclaré. En cas de désaccord, la note de domaine fait foi —
> c'est elle qui porte les preuves.

## La réponse courte

**Rien.** Depuis le `2026-08-03 11:57 UTC`, le compte de facturation GCP est fermé et toutes les
requêtes — y compris sur l'URL Cloud Run directe — renvoient `503` avant d'atteindre le code.

Il faut donc lire tout ce qui suit à deux niveaux : *ce que le code ferait si la production
tournait*, et *ce qui est réellement servi aujourd'hui*, qui est vide. Le chemin de retour est
dans [[infra-gcp-deploiement]] et le [runbook](../../docs/RUNBOOK_BILLING_RESTORE.md).

## La table des statuts

`statut` décrit l'état du domaine **à la date portée par `maj`**, pas la qualité de sa conception.

| Domaine | Statut | Vérifié le |
| --- | --- | --- |
| [[architecture-hexagonale-di]] | vivant | 2026-08-11 |
| [[frontend-design-system]] | vivant | 2026-08-13 |
| [[tests-qualite]] | vivant | 2026-08-13 |
| [[companion]] | partiel | 2026-08-13 |
| [[economie-bx]] | partiel | 2026-08-11 |
| [[explore-recommandations]] | partiel | 2026-08-13 |
| [[garde-fous-moderation]] | partiel | 2026-08-13 |
| [[ghost-labs]] | partiel | 2026-08-13 |
| [[graphe-de-connaissances]] | partiel | 2026-08-11 |
| [[inference]] | partiel | 2026-08-11 |
| [[jeux]] | partiel | 2026-08-11 |
| [[manga-suwayomi]] | partiel | 2026-08-13 |
| [[recherche-rag]] | partiel | 2026-08-11 |
| [[securite-conformite]] | partiel | 2026-08-13 |
| [[social-temps-reel]] | partiel | 2026-08-13 |
| [[infra-gcp-deploiement]] | **cassé** | 2026-08-11 |
| [[pipeline-de-donnees]] | **cassé** | 2026-08-13 |

Trois domaines seulement sont `vivant`, et ce sont les trois qui ne dépendent d'aucune
infrastructure : l'architecture, le système de design, la suite de tests.

## Les quatre familles d'écart

En parcourant les 17 notes, les écarts entre ce qui est annoncé et ce qui est servi se rangent en
quatre familles. Chacune a son mode de détection propre, et c'est ce qui les rend utiles à
distinguer.

### 1. Ce qui est corrigé au dépôt mais pas déployé

Le déploiement en production n'est **jamais** déclenché par un `push` — voir
[[infra-gcp-deploiement]]. Une CI verte ne dit donc rien de ce qui est servi. Sont dans ce cas les
trois correctifs de coût GPU, la déplanification du job d'ingestion et le passage de la carte du
monde en première étape ([[pipeline-de-donnees]]).

### 2. Ce qui est câblé mais inerte faute d'un artefact ou d'un tag

Le pré-filtre CPU du garde-fou démarre armé mais sans modèle et **échoue ouvert**, donc sans panne
visible ([[garde-fous-moderation]]). L'étage de modération sur le petit modèle attend une
reconstruction manuelle de l'image brain ([[inference]]). Un tag de modèle non cuit dans l'image se
lit en aval comme « le service est hors ligne ».

### 3. Ce qui ne peut pas fonctionner par conception

Suwayomi pointe sur `127.0.0.1` et n'est défini nulle part en déploiement : toute la lecture de
scans est morte pour un visiteur, et un test du dépôt s'appuie explicitement sur ce fait
([[manga-suwayomi]]). Le magasin de vecteurs est vide parce que son unique chemin d'écriture est un
talon ([[recherche-rag]], [[pipeline-de-donnees]]).

### 4. Ce que la documentation dit encore et qui a changé

Le README est remarquablement honnête — sa section « Known Limitations » est fiable — mais elle
décrit un instant. Le câblage de trois services de laboratoire a été réparé depuis
([[ghost-labs]]). Symétriquement, `EXPLICATION_IA.md` décrit une architecture cible dont aucun des
modèles cités n'est dans le code ([[inference]]).

## Ce qu'il faut retenir

La question « est-ce que ça marche ? » n'a pas de réponse unique sur ce projet. Elle se décompose
en trois : **est-ce écrit ?** (presque toujours oui), **est-ce déployé ?** (presque jamais), **est-ce
alimenté ?** (rarement). Les trois se vérifient par des moyens différents, et c'est ce que les
notes de domaine documentent.

Pour reprendre le travail : [[par-quoi-reprendre]]. Pour la facture : [[ou-part-l-argent]].
