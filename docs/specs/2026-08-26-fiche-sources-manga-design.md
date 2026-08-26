# Manga accessibles depuis les fiches, rangés par extension et par langue — design

Date : 2026-08-26
Statut : validé en séance, prêt pour le plan d'implémentation

## 1. Problème

Une fiche manga du catalogue n'offre aujourd'hui qu'une seule voie de lecture,
et seulement si l'œuvre a été importée depuis Suwayomi : tout le chemin de
lecture — chapitres, progression, téléchargements — est ancré sur un
identifiant `suwayomi:<source>:<id>` qui désigne **une** source.

Les fiches issues du catalogue Animetix (AniList) n'ont, elles, aucun lien
Suwayomi : on peut consulter l'œuvre, pas la lire. Et rien n'indique sur quelles
sources ni dans quelles langues elle existe.

## 2. Décisions cadrantes

Prises en séance, elles fixent tout le reste :

| Sujet | Décision |
| --- | --- |
| Portée | Toutes les fiches manga, y compris sans lien Suwayomi |
| Liaison | La fiche mémorise ses sources (table dédiée) |
| Chapitres | Une source active à la fois |
| Découverte | À la demande, par un bouton ; résultat persisté |
| Éventail | Côté serveur (approche A) |

## 3. Ce qui existe et qu'on réutilise

- `groupSourcesByExtension` (`frontend/src/pages/explore/tachidesk/globalSearch/`)
  groupe les sources par extension et élit un représentant selon la langue de
  l'application. Règle non triviale, déjà testée.
- `useGlobalSearch` éventaille côté client pour l'explorateur. **Il n'est pas
  modifié** : le nouveau chemin vit à côté.
- `ChapterList` s'affiche déjà sur la fiche pour les manga.
- `MediaItem.alternative_titles` (JSON) fournit des requêtes de repli.

### Pourquoi l'éventail passe côté serveur ici

Le commentaire de `useGlobalSearch` justifie explicitement l'éventail **client**
pour l'explorateur : affichage au fil de l'eau, isolation des pannes, aucune
concurrence à écrire côté backend. Ces raisons valent pour une recherche
interactive.

Le travail est différent ici : produire une **liaison durable, partagée par tous
les visiteurs**, qui survit à une navigation et n'est faite qu'une fois. C'est ce
qui justifie une réponse différente, et non un désaccord avec le choix antérieur.

## 4. Modèle de liaison

Nouvelle table `MangaSourceBinding` (migration `0064`, la dernière étant `0063`).

| Champ | Type | Rôle |
| --- | --- | --- |
| `manga` | FK `MediaItem`, `limit_choices_to={"media_type": "Manga"}` | la fiche |
| `source_id` | CharField | source Suwayomi |
| `suwayomi_manga_id` | CharField | l'œuvre dans cette source |
| `source_name` | CharField | dénormalisé |
| `extension_pkg` | CharField | dénormalisé |
| `lang` | CharField | dénormalisé |
| `matched_title` | CharField | le titre **tel qu'il apparaît dans la source** |
| `chapter_count` | IntegerField, null | dernier décompte connu |
| `is_active` | BooleanField | alimente la `ChapterList` |
| `discovered_at`, `last_synced_at` | DateTimeField | traçabilité |

Contraintes :

- `unique_together = ("manga", "source_id")`
- `UniqueConstraint(fields=["manga"], condition=Q(is_active=True),
  name="one_active_binding_per_manga")`

La contrainte partielle met la règle « une seule source active » dans la base
plutôt que dans du code applicatif qu'une seconde vue oublierait de respecter.

### Pourquoi dénormaliser

La VM Suwayomi **dort par défaut** (cf.
`docs/specs/2026-08-25-suwayomi-online-design.md`). Si la fiche devait demander à
Suwayomi le nom et la langue de chaque source pour s'afficher, **ouvrir une
fiche réveillerait la machine** — exactement le levier de coût que le réveil à la
demande sert à éviter.

Avec ces trois colonnes, la fiche rend « Mangakawaii (fr) — 308 chapitres » sans
un seul appel à Suwayomi. La machine ne se lève que pour lire ou pour découvrir.

`matched_title` sert la même franchise : les sources renomment beaucoup, et une
correspondance douteuse doit être visible **avant** le clic.

## 5. Découverte

`POST /api/v1/media/Manga/{media_id}/source-bindings/discover/` — `IsAuthenticated`.
La découverte réveille la VM et lance des recherches : elle ne peut pas être
offerte aux visiteurs anonymes.

### Le client fournit la liste des sources à sonder

Le serveur ne calcule **pas** les représentants. La règle (langue de
l'application → `en` → `all` → premier par ordre alphabétique) vit dans
`groupSourcesByExtension`, en TypeScript, et dépend de la langue de
l'utilisateur. La réimplémenter en Python créerait deux vérités pour une règle
subtile, qui divergeraient au premier ajustement.

Le client envoie donc les ~25 identifiants représentatifs ; le serveur éventaille
ce qu'on lui donne. **Plafond : 40 identifiants**, au-delà la requête est
refusée — sinon rien n'empêche un client d'en demander 106 et de faire payer la
machine.

### Exécution

- `ThreadPoolExecutor` borné à **8**. ~25 recherches à 1-3 s ≈ 10 s de réponse.
- Une source qui échoue ou expire **n'interrompt pas** les autres : son erreur
  est consignée et la réponse nomme les sources muettes. Une découverte
  partielle est un résultat, pas un échec.

### Correspondance des titres

Une recherche rend des candidats ; rien ne garantit que le premier soit la bonne
œuvre.

1. Normalisation : minuscules, accents et ponctuation retirés, espaces
   compactés.
2. Comparaison **exacte** contre `title`, `title_english`, `title_native` et
   chaque entrée de `alternative_titles`.
3. Correspondance exacte → **liaison créée**.
4. Tout le reste → `suggestions`, **non persistées**, confirmables d'un clic
   (ce qui crée alors la liaison).

Lier automatiquement sur une correspondance approximative produirait des fiches
« One Piece » pointant vers « One Piece Digital Colored Comics », sans que
personne ne s'en aperçoive avant d'ouvrir un chapitre. **Une liaison fausse est
pire qu'une liaison absente : l'absence se voit, l'erreur se lit.**

Les titres alternatifs servent de requêtes de repli quand le titre principal ne
rend rien — les sources françaises indexent « L'Attaque des Titans » là où le
catalogue porte « Shingeki no Kyojin ».

### Réponse

```json
{
  "bindings": [ /* liaisons créées ou déjà connues */ ],
  "suggestions": [ /* candidats non exacts, à confirmer */ ],
  "unreachable": [ /* sources muettes, nommées */ ]
}
```

### Second temps : les langues d'une extension

`POST .../discover/?extension=<pkg>` ne sonde que les déclinaisons de langue de
l'extension dépliée. C'est ce qui évite les 61 recherches MangaDex : la
découverte initiale coûte ~25 appels, et l'on ne paie les langues que des
extensions réellement ouvertes.

**Fait mesuré le 2026-08-26** : les 61 déclinaisons de MangaDex sont des sources
DISTINCTES, avec des identifiants et des résultats différents (`af` rend 1 titre,
`en` en rend 20). Il n'existe aucun raccourci « une recherche par extension
couvre toutes ses langues ».

## 6. Bascule de source

`POST .../source-bindings/{id}/activate/` — `IsAuthenticated`, dans une
transaction. Trois défauts se règlent ici.

### 6.1 Un bug existant : `upsert_chapter` n'actualise rien

`upsert_chapter` est un `get_or_create`
(`backend/adapters/persistence/django_manga_repository_adapter.py:35-49`) : sur
un chapitre déjà en base, les `defaults` sont ignorés, donc `external_id` **ne
bouge pas**. Basculer sur Mangakawaii laisserait les chapitres pointer vers
l'ancienne source — on lirait Scan VF en croyant lire Mangakawaii.

Passage en `update_or_create`, **en gardant** le garde existant qui n'écrit
`external_id` que s'il n'est pas nul : sans lui, une source qui ne rend pas
d'identifiant effacerait un identifiant valide. Effet de bord bienvenu :
re-synchroniser une même source rafraîchit enfin les titres de chapitres.

### 6.2 Ce qui reste de l'ancienne source

`MangaChapter` porte `unique_together = ("manga", "number")` : sous une fiche, le
chapitre 12 n'existe qu'une fois. Un chapitre présent en base mais absent de la
nouvelle source garde un `external_id` périmé.

Le supprimer serait le réflexe — et `MangaReadingProgress` étant en CASCADE sur
le chapitre, **la progression partirait avec**.

Ajout d'un booléen `is_available` sur `MangaChapter` (additif, sans toucher à
l'unicité, `default=True` + `db_default=True` — même raison que `is_bookmarked` :
une révision candidate migre pendant que l'ancienne sert le trafic). Après chaque
synchronisation, les chapitres non revus passent à `false` : la fiche les grise
au lieu de les proposer, et leur progression **survit** pour un retour à la
source d'avant.

### 6.3 Ce que devient la progression

Les lignes de chapitre survivant à la bascule, `MangaReadingProgress` survit avec
elles : `is_read` et `is_bookmarked` sont **préservés**. C'est le bon
comportement — « j'en suis au chapitre 500 » reste vrai quelle que soit la
source.

`last_page_read` **ne l'est pas**. La page 14 d'un chapitre chez Scan VF n'est
pas la page 14 du même chapitre chez Mangakawaii : découpages et nombres de pages
diffèrent. Conserver cette valeur rouvrirait le chapitre au mauvais endroit **en
prétendant que c'est le bon**. Elle est donc remise à zéro pour les seuls
chapitres dont l'`external_id` a changé.

Les `MangaPage` de ces mêmes chapitres sont purgées : elles appartiennent à
l'ancienne source, et rien n'a de progression accrochée à elles.

Principe : **on garde ce qui reste vrai d'une source à l'autre, on jette ce qui
devient un mensonge.**

## 6bis. Comment la ChapterList sait quelle source lire

`_sync_chapters_from_external`
(`backend/core/domain/services/manga_service.py:60-92`) extrait aujourd'hui la
source de l'identifiant : `manga_id.startswith("suwayomi:")`, puis
`parts[2]`. Pour une fiche AniList il n'y a **rien à extraire** — c'est
précisément le cas que cette fonctionnalité ouvre.

Nouvelle règle de résolution, dans cet ordre :

1. Une liaison **active** existe pour ce manga → on utilise son
   `suwayomi_manga_id`. C'est le chemin normal une fois la fonctionnalité en
   place.
2. Sinon, l'identifiant est de la forme `suwayomi:<source>:<id>` → on l'extrait,
   comme aujourd'hui. Ce repli garde en marche **toutes les œuvres déjà
   importées**, sans migration de données ni rétro-remplissage.
3. Sinon → aucune source, la `ChapterList` reste vide et la fiche invite à
   lancer la découverte.

La liaison prime sur l'identifiant : une œuvre importée peut ainsi être
rebasculée sur une autre source sans que son identifiant historique la ramène en
arrière au prochain rafraîchissement.

**Rétro-remplissage volontairement omis.** On pourrait créer une liaison active
pour chaque manga `suwayomi:*` existant au moment de la migration. Ce n'est pas
fait : le repli de l'étape 2 les sert déjà, et une migration de données qui
parcourt le catalogue pour créer des lignes qu'aucun code ne lira tant que
l'utilisateur n'a pas cliqué est un risque sans contrepartie. La liaison naîtra
au premier passage par la découverte.

## 7. Affichage

`GET /api/v1/media/Manga/{id}/source-bindings/` — `AllowAny`, et **ne touche
jamais Suwayomi**. C'est le dividende du §4 : un visiteur anonyme, machine
éteinte, voit sur quelles sources l'œuvre existe.

Composant `SourceBindingsSection`, placé **au-dessus** de la `ChapterList`
puisqu'il décide de ce qu'elle affiche.

```
Mangakawaii        ● active     fr · 308 ch
Scan VF                         fr · 1196 ch
MangaDex                        en · 1150 ch    ⌄ 3 autres langues
Comick                          en · 812 ch     ⌄ 5 autres langues
```

- Groupement par extension, puis par langue.
- Déplier une extension déclenche la découverte ciblée (§5).
- Un `matched_title` différent du titre de la fiche s'affiche en clair.
- Le bouton « Chercher où lire ce manga » n'apparaît qu'aux comptes connectés.

### Le visiteur anonyme

La décision du bouton referme le trou signalé le 2026-08-25 : la recherche est un
POST derrière `IsAuthenticatedOrReadOnly` et renvoyait 403 aux anonymes ; la
découverte étant authentifiée par conception, la question ne se pose plus ici.

Propriété heureuse : **le premier compte connecté qui clique découvre les sources
pour tout le monde**, définitivement.

Ce qu'un anonyme ne peut toujours pas faire : réveiller la machine. Il voit les
liaisons et les chapitres déjà synchronisés ; les pages lui rendent
`503 asleep`, et l'avis de réveil existant dit quoi faire.

## 8. Erreurs

| Situation | Réponse |
| --- | --- |
| Découverte partielle | Les sources muettes sont **nommées**, pas tues |
| Aucune correspondance | Message distinguant « cherché, rien trouvé » de « jamais cherché » — ce ne sont pas le même geste ensuite |
| Suwayomi endormi pendant une découverte | Le 503 enrichi (`state`) et la reprise plafonnée existants s'appliquent tels quels |
| Plus de 40 sources demandées | 400 explicite, pas une troncature silencieuse |

## 9. Découpage des unités

| Unité | Rôle | Dépend de |
| --- | --- | --- |
| `MangaSourceBinding` (modèle) | la liaison fiche ↔ sources | `MediaItem` |
| `title_matching.py` | normalisation + correspondance exacte | rien (fonctions pures) |
| `SourceDiscoveryService` | éventail borné, création des liaisons | adaptateur Suwayomi, correspondance |
| `SourceActivationService` | bascule transactionnelle + resynchro | dépôt manga |
| vues `source-bindings` | HTTP : lister, découvrir, activer | les deux services |
| `SourceBindingsSection` (front) | affichage groupé | `GET source-bindings` |

`title_matching` est isolé parce que c'est la seule partie où une erreur est
invisible : une règle trop laxiste lie la mauvaise œuvre sans rien signaler. Une
fonction pure se teste en table.

## 10. Tests

Contrainte du dépôt : **zéro appel réseau réel ajouté** (cf.
`unit-tests-make-real-network-calls`). L'adaptateur Suwayomi est doublé.

**Backend**

- *Correspondance* : exacte acceptée sur les quatre champs de titre et sur les
  titres alternatifs ; approximative **refusée** et rendue en suggestion ;
  normalisation (accents, ponctuation, casse) en table.
- *Découverte* : plafond de 40 respecté (400 au-delà) ; une source en échec
  n'emporte pas les autres et est nommée dans `unreachable` ; une liaison déjà
  connue n'est pas dupliquée.
- *Contrainte* : activer une seconde source désactive la première ; la contrainte
  partielle rend impossible deux actives.
- *Bascule* — le cœur : `is_read` et `is_bookmarked` préservés ;
  `last_page_read` remis à zéro pour les seuls chapitres dont l'`external_id`
  change ; chapitres absents de la nouvelle source passés à `is_available=false`
  **avec leur progression intacte** ; `MangaPage` de l'ancienne source purgées ;
  `external_id` effectivement mis à jour (le test qui rougit sur le
  `get_or_create` actuel).
- *Permissions* : `GET` public, `discover` et `activate` authentifiés.

**Front**

- Groupement extension → langue.
- La section s'affiche **sans aucun appel réseau** quand les liaisons sont en
  base — vérifié par mutation.
- Le bouton de découverte est absent pour un anonyme.

**Piège de CI** : trois nouvelles routes changent le schéma OpenAPI. Régénérer
`schema.yaml` via `python scripts/sync_api.py`, qui force SQLite. Et lancer
`pytest` **sans argument depuis la racine** : `tests/test_di_hygiene.py` et
`tests/scripts/test_vault_generate_map.py` vivent hors de `tests/api`.

## 11. Hors périmètre

- Les fiches anime (proposer le manga d'un animé) : titres divergents, autre
  problème.
- Le remplacement de l'explorateur Tachidesk : découvrir et lire une œuvre
  précise sont deux gestes différents.
- La modification de `useGlobalSearch` : le nouveau chemin vit à côté.
- Les chapitres multi-sources simultanés (`unique_together` élargi à la source) :
  écarté au profit d'une source active à la fois.
- Un job de pré-découverte nocturne : écarté au profit du bouton.
