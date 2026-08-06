# Format du fichier d'export de bibliothèque manga

**Version du format : 1** — implémentée par
`backend/api/animetix/api/core/library_backup.py` (routes
`GET …/library/export/` et `POST …/library/import/`, `IsAuthenticated`).

Ce document est la référence **versionnée** du contrat de fichier. La
conception complète (preuves relevées sur l'instance Suwayomi, alternatives
écartées) vit dans `docs/superpowers/specs/2026-08-05-manga-library-export-design.md`,
qui est gitignoré — seul le présent document fait foi entre machines.

## Ce que le fichier sauvegarde

La bibliothèque de l'utilisateur dans la base de l'application —
`FavoriteManga`, `MangaCategory`, `MangaReadingProgress`. **Pas** la
bibliothèque de Suwayomi (`createBackup`/`restoreBackup`) : elle est vide par
construction, l'application ne l'alimente jamais et se sert de Suwayomi comme
proxy de sources.

## Le fichier

```json
{
  "format": "animetix-manga-library",
  "version": 1,
  "exported_at": "2026-08-05T12:00:00Z",
  "portable": true,
  "categories": [{ "name": "À lire", "position": 0 }],
  "works": [
    {
      "external_id": "suwayomi:5104384223103778991:50",
      "source_id": "5104384223103778991",
      "url": "/catalogue/naruto/",
      "title": "Naruto",
      "favorite_status": "reading",
      "last_read_chapter": 3.0,
      "categories": ["À lire"],
      "chapters": [
        { "number": 1.0, "last_page_read": 12, "is_read": false, "is_bookmarked": true }
      ]
    }
  ]
}
```

- Une œuvre ni favorite, ni catégorisée, ni porteuse de progression n'est pas
  exportée : le fichier décrit une bibliothèque, pas un catalogue.
- Les catégories sont référencées **par nom**, jamais par identifiant (un id
  de catégorie est local à la base) ; l'import crée les manquantes.
- `favorite_status` ∈ `reading` / `plan_to_read` / `completed` ; `null` si
  l'œuvre n'est pas favorite (progression seule).

## L'identité portable : le couple `(source_id, url)`

`external_id` vaut `suwayomi:<sourceId>:<mangaId>` où `mangaId` est un
**auto-incrément interne à l'instance** Suwayomi — il ne survit pas à une
réinstallation. Le couple `(source_id, url)` si : `source_id` est le hachage
stable de l'extension et de sa langue, `url` la clé de l'œuvre chez la
source. **Le couple, pas l'`url` seule** — deux variantes de langue de
MangaDex partagent l'`url` et ne diffèrent que par le `source_id`.

Garde-fou symétrique des deux côtés :

- **À l'export**, l'`url` rendue par Suwayomi n'est retenue que si son
  `sourceId` correspond à celui de l'`external_id` local ; sinon `url: null`
  (l'œuvre reste restaurable par `external_id` sur la même instance).
- **À l'import**, une identité `(sourceId, url)` dont le `sourceId` rendu par
  Suwayomi ne correspond pas à l'`external_id` local du candidat est ignorée.

`portable: false` à la racine signale qu'au moins une œuvre n'a pas d'`url`
(Suwayomi injoignable ou identité non confirmée) : le fichier reste utilisable
pour restaurer la **même** instance.

## Résolution à l'import, dans cet ordre

1. `external_id`, s'il existe dans le catalogue local ;
2. sinon le couple `(source_id, url)`, confronté à Suwayomi — la recherche est
   **bornée aux sources citées par le fichier**, jamais une énumération du
   catalogue local entier ;
3. sinon l'œuvre est **ignorée et listée** dans `skipped`.

**Jamais de résolution par titre.** Une progression posée sur la mauvaise
œuvre est pire que pas de restauration du tout.

## L'import fusionne et ne recule jamais

- Aucune suppression ; `last_page_read` et `last_read_chapter` prennent le
  maximum ; `is_read` / `is_bookmarked` passent de faux à vrai, jamais
  l'inverse ; le `status` d'un favori existant n'est pas écrasé (non ordonné).
- L'import est donc **rejouable sans dégât** — et ne peut pas servir à retirer
  un favori ni dé-marquer un chapitre.
- Revers de la garantie : toute valeur douteuse acceptée serait permanente.
  D'où : **hors bornes = absent, jamais clampé** (`last_page_read` au-delà de
  l'int32 Postgres, `last_read_chapter` au-delà de 100 000, non-fini,
  illisible) et seuls les booléens littéraux comptent (`"false"` ≠ `false`).

## Le rapport d'import

```json
{ "applied": 3, "skipped": [{ "title": "…", "reason": "unresolved" }],
  "partial": [{ "title": "…", "missing_chapters": 12 }] }
```

- `applied` : œuvres où quelque chose a réellement été écrit ;
- `skipped` : rien n'a été restauré (œuvre non résolue) ;
- `partial` : l'œuvre **est** rattachée (favori, catégories) mais une partie
  de sa progression n'a pas trouvé de `MangaChapter` local — cas normal d'une
  installation fraîche, les chapitres étant créés paresseusement. Réparable :
  ouvrir la liste des chapitres de l'œuvre, puis réimporter.

## Refus (400, rien n'est appliqué)

`format` inconnu ; `version` absente/mal typée (`invalid_payload`) ou
supérieure à celle connue (`unsupported_version`) ; structure invalide
(`works`/`categories` pas des listes d'objets) ; plafonds dépassés
(5 000 œuvres, 500 catégories après fusion déclarées + citées,
200 000 chapitres). Une valeur-feuille illisible dans une œuvre bien formée
n'est jamais un refus : elle est traitée comme absente.

## Évolution du format

Incrémenter `version` à tout changement non rétrocompatible : un import
refuse franchement une version plus récente que la sienne plutôt que de
l'interpréter à moitié. Les tests de contrat vivent dans
`tests/api/test_library_backup.py` (aller-retour par `external_id` **et** par
identité portable).
