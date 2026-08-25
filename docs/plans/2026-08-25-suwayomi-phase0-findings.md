# Suwayomi depuis GCP — constatations de la phase 0

Date : 2026-08-25
Méthode : VM jetable `e2-small` en `europe-west9-b`, Suwayomi
`v2.3.2243` (`ghcr.io/suwayomi/tachidesk:stable`), dépôt Keiyoushi ajouté,
9 extensions installées, **93 sources actives** mesurées une par une.
Chaîne mesurée par source : `fetchSourceManga(POPULAR)` → `fetchManga` →
`fetchChapters` → `fetchChapterPages`.

## Verdict : **GO**

Le blocage Cloudflare sur IP datacenter, qui était le risque n° 1 du design,
**ne s'applique pas à la majorité des sources**. Sept familles d'extensions sur
neuf récupèrent des pages d'images réelles depuis une IP GCP.

## Résultats par source

| Source | pkgName | Langues | Recherche | Pages | Verdict |
| --- | --- | --- | --- | --- | --- |
| MangaDex | `eu.kanade.tachiyomi.extension.all.mangadex` | 61 | 61/61 | 26/61 | **utilisable** |
| Comick (Unoriginal) | `eu.kanade.tachiyomi.extension.all.comicklive` | 18 | 18/18 | 1/18 | **utilisable** |
| Weeb Central | `eu.kanade.tachiyomi.extension.en.weebcentral` | 1 | 1/1 | 1/1 | **utilisable** |
| Mangakakalot | `eu.kanade.tachiyomi.extension.en.mangakakalot` | 1 | 1/1 | 1/1 | **utilisable** |
| Mangakakalot.fun | `eu.kanade.tachiyomi.extension.en.mangakakalotfun` | 1 | 1/1 | 1/1 | **utilisable** |
| ComicK Fanmade | `eu.kanade.tachiyomi.extension.en.comickfan` | 1 | 1/1 | 1/1 | **utilisable** |
| Bbato | `eu.kanade.tachiyomi.extension.en.bbato` | 1 | 1/1 | 1/1 | **utilisable** |
| AnimeSama | `eu.kanade.tachiyomi.extension.fr.animesama` | 1 | 1/1 | 0/1 | partiel |
| MangaFire | `eu.kanade.tachiyomi.extension.all.mangafire` | 7 | 0/7 | 0/7 | **bloqué** |
| Local source | — | 1 | — | — | sans objet (vide par nature) |

Volumes observés sur les sources anglaises, qui sont les plus riches :

| Source | Chapitres du 1ᵉʳ titre | Pages du 1ᵉʳ chapitre |
| --- | --- | --- |
| Mangakakalot | 3877 | 20 |
| Mangakakalot.fun | 3865 | 20 |
| ComicK Fanmade | 1357 | 42 |
| Weeb Central | 1191 | 57 |
| Comick (en) | 10 | 123 |

## Lecture honnête des échecs

**MangaFire est réellement bloqué.** Les 7 langues échouent dès
`fetchSourceManga`, avant tout autre appel. C'est le profil d'un refus à
l'entrée.

**AnimeSama est partiel, et c'est cohérent avec le local.** La recherche rend
48 résultats et la fiche passe, mais les chapitres échouent. C'était déjà la
source problématique depuis le poste résidentiel — le passage sur IP GCP ne
l'aggrave pas de façon décisive, il ne la répare pas non plus.

**Les `chapters=KO` de MangaDex ne sont probablement PAS un blocage GCP, et je
ne peux pas l'affirmer.** 35 des 61 langues de MangaDex échouent sur
`fetchChapters` alors que la recherche et la fiche passent sur les 61, et que
26 autres langues vont jusqu'aux images. Une source qui alterne succès et échec
sur le même hôte ressemble à de la limitation de débit — la sonde a martelé
l'API MangaDex 61 fois d'affilée sans pause. Le mesurer proprement demanderait
de réessayer avec un espacement, ce qui n'a pas été fait. **À ne pas citer comme
une limite de GCP sans cette contre-mesure.**

## Conséquences pour l'implémentation

1. `extensions.json` (tâche 10) est renseigné avec les sept `pkgName` marqués
   *utilisable*. MangaFire n'y figure pas.
2. Trois défauts du plan ont été corrigés grâce à cette sonde, avant qu'ils
   coûtent quoi que ce soit :
   - `createExtensionRepo` / `extensionRepos` **n'existent pas** sur
     Suwayomi v2.3.2243 (`FieldUndefined`). Les vrais noms sont
     `addExtensionStore(input:{indexUrl})` et `extensionStores`.
   - Suwayomi **normalise** l'URL du dépôt : on fournit
     `.../repo/index.min.json`, il enregistre
     `https://github.com/keiyoushi/extensions/raw/repo/index.pb`. Le contrôle
     d'idempotence par égalité de chaîne n'aurait jamais correspondu et le
     dépôt aurait été ré-ajouté à chaque démarrage.
   - `europe-west9-a` n'a plus de capacité `e2-small`
     (`resource_availability`). La production vise donc `europe-west9-b`. Le
     sous-réseau étant régional (`10.200.0.0/20`), ni l'adressage ni le
     pare-feu ne changent.
3. Le pare-feu doit être posé **avant** la création de la machine :
   `default-allow-ssh` couvre `0.0.0.0/0` **sans tag cible** et s'applique donc
   à toute instance du projet.
4. Suwayomi embarque un Chromium headless (visible dans les logs par les
   erreurs dbus, sans conséquence). C'est vraisemblablement ce qui lui permet
   de franchir certains défis Cloudflare — et une raison de plus de ne pas
   descendre sous 2 Go de RAM.

## Nettoyage

La VM sonde `suwayomi-probe` et la règle temporaire `suwayomi-probe-iap` ont
été supprimées. Les trois règles de pare-feu `suwayomi-*` sont conservées :
elles sont celles de la tâche 11.
