# Fiches enrichies — réponse au refus AdSense « contenu à faible valeur »

_2026-09-24. Stratégie et périmètre décidés par le propriétaire : élaguer, puis
enrichir les fiches (A+B+C) ; synopsis français traduits une fois et stockés._

## Constat mesuré (Googlebot, rendu serveur, 2026-09-24)

- 71 URL `/fr/` au sitemap : médiane **74 mots**, 55 sous 100, presque toutes le
  même gabarit de 69 mots (outil derrière compte). → **Étape 1 livrée** (`ca10251c`) :
  seules les pages qui ont un corps serveur (`seo/content.py`) sont indexables,
  71 → 16.
- Les fiches d'œuvres, seul contenu de catalogue, sont en `noindex` et hors
  sitemap (`MEDIA_PAGES_INDEXABLE` non posé). Le serveur n'en rend que synopsis,
  type, année, genres (~170-250 mots), alors que la page React montre aussi le
  colophon, les personnages, les seiyuu, les micro-tags et les œuvres liées.
- **0 / 2 184 anime** ont un `synopsis_fr` : chaque fiche `/fr/` porte un texte anglais.
- La base porte par anime : `tags` (classés), `studios`, `source`, `episode_count`,
  `relations`, `recommendations` (pondérées), `popularity`. Les voisins
  vectoriels (`anime_thematic`) coûtent ~800 ms à la volée.

## Règle qui contraint tout le reste

Le serveur ne rend **que ce que la page affiche** (`seo/content.py`, `seo/media.py`
`_sections`) : sinon c'est du cloaking, bien plus coûteux qu'un refus. Toute
section nouvelle entre donc **dans la page React ET dans le pré-rendu**, par la
même donnée d'API.

## A — Pré-rendre ce que la fiche montre déjà

`seo/media.py::_sections` gagne, dans l'ordre de la page : colophon (studio,
épisodes, source, note, popularité), personnages principaux (≤ 12, liens vers
`/character/<id>/`), seiyuu, micro-tags, œuvres liées (liens vers leurs fiches
quand elles sont au catalogue). Mêmes champs que l'API de la fiche, mêmes plafonds
que l'affichage. Tests : chaque section apparaît quand la donnée existe, disparaît
sinon ; un test de parité relit les clés que la page React consomme.

## B — Deux sections nouvelles, page + serveur

1. **Thèmes** : `metadata.tags`, 10 premiers (ordre AniList = rang).
2. **Proches selon Animetix** : 6 voisins dans `anime_thematic` / `manga_thematic`,
   **précalculés** par une commande (`build_media_neighbours`, CPU, job
   `build-text-index`) et stockés dans `metadata.neighbours` ; la vue de détail les
   expose, la page et le pré-rendu les affichent. Jamais calculés à la requête.

## C — Ouvrir l'indexation, filtrée par la qualité

Une fiche est indexable si `MEDIA_PAGES_INDEXABLE` ET `is_rich(item)` :
synopsis ≥ 60 mots dans la langue servie, et au moins 3 sections en plus du
synopsis. Un seul prédicat, lu par `MediaSitemap.items()` ET `_with_indexing_policy`
(même principe que `media_pages_indexable()` aujourd'hui). Plafond
`SITEMAP_MEDIA_LIMIT` par popularité. Personnages et staff restent dehors.

## D — Synopsis français

Commande `translate_synopses` : pour les fiches qui passent `is_rich` en anglais,
traduit par le brain (27B) et écrit `synopsis_fr`. Idempotente (ne retraduit pas),
bornée (`--limit`), relue sur un échantillon avant d'ouvrir. Tant qu'une fiche n'a
pas de `synopsis_fr`, sa version `/fr/` échoue `is_rich` → `noindex`, et sa version
`/en/` peut être indexée.

## Ordre et preuve

A → B → D → C (on n'ouvre l'index qu'une fois le contenu en place). Chaque étape :
TDD, déploiement candidat, mesure Googlebot (mots rendus, `robots`) sur un
échantillon. **Ne pas redemander l'examen AdSense avant que Google ait relu les
fiches** (Search Console : pages indexées), donc probablement après le 1er octobre.
