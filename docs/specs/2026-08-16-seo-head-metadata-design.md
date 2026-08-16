# Métadonnées de page (`<head>`) — design

_2026-08-16 — suite de [`2026-08-10-sitemap-design.md`](2026-08-10-sitemap-design.md)_

## Le problème

Le sitemap déclare des URLs ; il ne dit rien de ce qu'elles contiennent. Or
tout le site sert le même `<title>Animetix - Quiz Anime &amp; Manga</title>`
(`frontend/index.html:11`), il n'existe aucun gestionnaire de `<head>`, pas une
balise `<meta name="description">`, aucun `canonical`, aucune donnée
structurée, aucune carte de partage. Le sitemap va donc présenter ~6 000 fiches
au titre identique à un moteur qui déduplique sur le titre.

C'est ce chantier, pas le sitemap, qui borne le gain d'indexation.

## Les quatre décisions

Elles sont prises et elles conditionnent tout le reste.

1. **Rendu serveur _et_ client.** Aucun robot de partage — Discord, Twitter,
   Facebook, Slack, WhatsApp — n'exécute le JavaScript : les cartes de partage
   sont _impossibles_ en client seul, et Googlebot exécute le JS avec un délai
   et sans garantie sur une SPA sans pré-rendu. Django injecte donc les balises
   dans `index.html` ; React 19 reprend la main pendant la navigation interne.
2. **L'URL fait foi pour la langue.** Aujourd'hui les préfixes `/fr/` et `/en/`
   sont décoratifs (§ i18n) ; poser des `hreflang` par-dessus déclarerait deux
   versions là où il n'y en a qu'une. Le correctif fait partie du chantier.
3. **Une seule source pour les chaînes**, le namespace `seo` des fichiers de
   locales, lu par les deux runtimes. Pas de table Python doublant une table
   TypeScript.
4. **Un résolveur de chemin, pas une déclaration par route.** Les fichiers de
   routes et de pages ne sont pas touchés : une fonction
   `chemin + langue → métadonnées`, écrite des deux côtés, alimentée par la
   même table.

## Architecture

| Pièce | Rôle |
| --- | --- |
| `frontend/public/locales/{fr,en}/translation.json`, namespace `seo` | La table. Les clés **sont les chemins** |
| `backend/api/animetix/seo.py` _(nouveau)_ | `resolve()`, `render_head()`, `inject()` |
| `backend/api/animetix/views/spa.py` | Appelle `inject()` sur le HTML rendu |
| `frontend/src/seo/` _(nouveau)_ | Résolveur miroir + `<PageMeta>` monté une fois dans `Layout` |

### La table

```json
"seo": {
  "/explore/": { "title": "…", "description": "…" },
  "/akinetix/": { "title": "…", "description": "…" }
}
```

Les clés sont les chemins littéraux, sans préfixe de langue, avec leur barre
oblique finale — exactement la forme de `STATIC_PATHS`. Aucune dérivation de
slug, donc aucune occasion de dériver.

**Conséquence sur le garde de complétude.** `translationCompleteness.test.ts`
ne peut pas couvrir ce namespace : il cherche des littéraux `'seo.xxx'` dans le
code source, or aucune clé n'est écrite en dur — elles viennent du `pathname`.
Le garde de `seo` est donc un test Python qui compare les clés du JSON à
`STATIC_PATHS`, dans **un seul sens** — toute clé `seo` doit être un
`STATIC_PATHS` déclaré — et dans les deux langues. C'était initialement pensé
« dans les deux sens » ; ça ne tient pas avec le palier 2 (§ Rédaction) qui
conçoit délibérément un repli composé pour 45 des 77 chemins, sans entrée dans
la table — exiger l'inverse (tout `STATIC_PATHS` a une clé `seo`) rendrait ce
garde rouge dès son introduction et ne retiendrait donc aucune régression
réelle. Le sens retenu reste utile : il attrape la copie orpheline — une clé
écrite pour un chemin renommé ou retiré du sitemap, qui ne s'afficherait plus
nulle part. Même arbitrage que `NAMESPACES` dans
`translationCompleteness.test.ts`.

### Le résolveur (Python)

```python
@dataclass(frozen=True)
class PageMetadata:
    title: str
    description: str
    canonical: str                # absolue, https, depuis settings.SITE_DOMAIN
    alternates: dict[str, str]    # {"fr": …, "en": …, "x-default": …}
    robots: str                   # "index,follow" | "noindex,follow"
    image: str                    # absolue
    og_type: str                  # website | video.tv_show | video.movie | book
    jsonld: list[dict]            # vide pour les pages statiques

def resolve(path: str, lang: str) -> PageMetadata
```

`path` arrive préfixé (`/fr/explore/`) ; le résolveur retire le préfixe et
travaille sur la forme canonique. Quatre cas :

1. **Chemin dans `STATIC_PATHS`** → lecture de la table. Clé absente → repli
   composé (§ Rédaction). Coût : une lecture de dictionnaire, le JSON étant lu
   une fois et mémoïsé au niveau module.
2. **`/media/<Type>/<id>/`** → une ligne `MediaItem`, `.only()` sur les colonnes
   utiles (§ Les fiches).
3. **Chemin dans `ALIASES`** → métadonnées de la cible et `canonical` vers elle
   (§ Liste blanche).
4. **Tout le reste** → métadonnées génériques du site et `noindex,follow`
   (§ Liste blanche).

Le résultat des fiches est mis en cache sur `(chemin, langue)`, TTL 1 h, dans le
même Redis que le sitemap. C'est le **fragment** qui est caché, jamais la
réponse HTTP : le bloc est anonyme, la réponse ne l'est pas nécessairement.

### L'injection

`spa_view` passe de `render(request, "index.html")` à
`loader.render_to_string("index.html", request=request)`, puis `inject()` fait
**un seul passage** et deux modifications :

- réécriture de l'attribut `lang` de `<html>`, figé à `fr` dans le fichier source ;
- insertion du bloc juste avant `</head>`, chaque nœud portant `data-seo="server"`.

**Si l'un des deux marqueurs est introuvable, le HTML est servi inchangé.**
Un défaut de SEO ne doit jamais rendre une page blanche ; l'appel complet est
enveloppé et journalisé.

L'alternative — mettre `{{ LANGUAGE_CODE }}` et un `{% block %}` dans
`frontend/index.html` — a été écartée : elle ferait vivre de la syntaxe Django
dans un fichier que Vite sert tel quel en développement.

### Le côté client

Un unique `<PageMeta>` monté dans `LayoutContent`, qui dispose déjà de
`useLocation()`. Il résout le `pathname` courant avec le miroir TypeScript et
rend les balises ; React 19 les hisse dans le `<head>` nativement — aucune
dépendance ajoutée, pas de Helmet.

**Le piège, et il est silencieux.** React 19 hisse ce qu'il rend mais n'efface
pas ce qu'il n'a pas produit : avec un `<title>` déjà posé par Django, on se
retrouve avec **deux** `<title>`, et c'est le premier — celui du serveur — qui
compte pour le navigateur comme pour Google. Le titre client serait donc ignoré
sans qu'aucun symptôme n'apparaisse. `<PageMeta>` retire donc les nœuds
`[data-seo="server"]` au moment où il prend la main.

La fiche d'œuvre surcharge via `<MediaMeta>` avec ce qu'elle a déjà chargé —
aucune requête supplémentaire. **Personnage et staff n'ont pas d'équivalent**
(§ Les fiches, note du 2026-08-16 après revue) : ces deux pages ne montent
aucun composant de métadonnées et reçoivent donc le bloc générique posé par le
serveur, sans rien par-dessus côté client.

## Les fiches

**Résolution.** `/media/<Type>/<id>/` → `MediaItem.objects.filter(media_type=…,
external_id=…)`. Le type est capitalisé (`Anime`, `Manga`, `Movie`) parce que
l'API renvoie `media_type` tel qu'il est stocké ; le sitemap livré déclare cette
forme et l'application produit cette forme. C'est cohérent, seulement inélégant.
Normaliser en minuscules serait une migration d'URLs (redirections + sitemap
régénéré) : **hors périmètre**, le `canonical` s'aligne sur l'existant.

**Titre et description par langue.** Titre : `title_english` en anglais, `title`
sinon. Description : `synopsis_fr` en français, `synopsis_en` en anglais, chacun
repliant sur l'autre. Effet appréciable : là où `synopsis_fr` est remplie, les
deux versions diffèrent réellement et le `hreflang` dit vrai — mieux que ce que
sert l'API aujourd'hui, qui ne négocie pas la langue
(`serializers/catalog.py:60` rend `synopsis_fr or description` quelle que soit
la requête).

Les synopsis AniList contiennent du HTML (`<br>`, `<i>`) : nettoyage des balises,
espaces normalisés, troncature à ~155 caractères sur une frontière de mot.

**`og:image`** = `image_url`, déjà absolue (CDN AniList).

**JSON-LD : pas de note agrégée, et c'est délibéré.** `MediaItem` porte `rating`
mais **aucun compteur de votes** — `popularity` est un nombre de favoris, pas un
nombre d'avis. `aggregateRating` exige `ratingCount` ou `reviewCount` ; brancher
`popularity` dessus fabriquerait une donnée et violerait les règles de données
structurées. On émet `TVSeries` / `Movie` / `Book` avec `name`, `description`,
`image`, `url`, `datePublished`, `genre`, plus un `BreadcrumbList`. Des étoiles
supposeraient d'abord d'ingérer un compteur d'avis : autre chantier.

**Personnages et staff.** Il n'existe **aucun modèle Django** `Character` ou
`Staff` — ces pages sont servies par une autre source (AniList, via l'API
catalogue). Le serveur ne peut donc pas les résoudre : bloc générique à froid.

**Note du 2026-08-16, après la revue finale de branche : rien côté client non
plus, et c'est délibéré.** Une version antérieure de ce document prévoyait de
composer de vraies balises client une fois les données de la fiche chargées
(sur le modèle de `<MediaMeta>`) — ça n'a **pas** été fait. `resolvePageMetadata`
classe ces deux routes en `DYNAMIC` (rend `null`, `<PageMeta>` s'efface) au nom
de cette promesse, mais aucun composant ne prend le relais : ni `CharacterDetailPage`
ni `StaffDetailPage` ne montent quoi que ce soit qui touche à `<head>`. Décision
prise après coup plutôt qu'en cours d'implémentation : ajouter deux composants
et leurs tests après la revue finale ferait entrer du code de fonctionnalité
non revu par la porte de service. Ces deux routes sont `noindex` et hors
sitemap — aucun effet sur le référencement — et le correctif du composeur de
titre (fix D de la revue finale) fait déjà passer leur `<title>` d'un id nu
(`7 — Animetix`) à un nom de section lisible (`Character — Animetix`), ce qui
couvre le cas de partage le plus visible. Le suivi (implémenter `<MediaMeta>`-like
pour ces deux pages) est tracé dans `TODO.md`, non coché.

### Deux corrections d'URL

**`/media/:mediaId/` est retirée.** Le TODO la présentait comme une URL
concurrente à arbitrer. Elle ne l'est pas : `MediaDetailPage:220` lit
`mediaType` **et** `itemId`, tous deux `undefined` sur la route à un segment ;
`useMediaDetail` reçoit `itemId=''`, son `enabled` est faux, la requête ne part
jamais et la page affiche « Œuvre introuvable » — toujours. Elle n'a jamais
servi de contenu, donc rien ne dépend d'elle. Elle retombe sur `NotFoundPage`.

**`SeichijunreiMapPage.tsx:179`** construit son lien média sans barre oblique
finale, contrairement aux six autres sites. Le `canonical` couvrirait le cas ;
autant réparer le lien.

## i18n : l'URL fait foi

Le défaut : `frontend/src/i18n/config.ts` n'a **aucun bloc `detection`**, donc
i18next applique son ordre par défaut où `navigator` passe **avant** `path` ; et
`uiStore.ts:57` change la langue **sans toucher à l'URL**. Les préfixes `/fr/` et
`/en/` ne décident donc de rien côté client : les deux URLs servent la langue du
navigateur. Googlebot crawlant en `en-US` verrait deux URLs au contenu identique
déclarées alternates l'une de l'autre.

Côté Django il n'y a rien à corriger : `LocaleMiddleware` est installé et
`get_language()` reflète bien le préfixe.

Trois gestes :

1. **Un détecteur i18next sur mesure**, plutôt que le `lookupFromPathIndex`
   intégré : celui-ci lit le premier segment, or en développement le chemin est
   `/static/fr/…` et le premier segment vaut `static`. Le détecteur réutilise le
   motif de `getBasename()` (`AppRouter.tsx:38`) — une seule définition de « où
   est la langue dans l'URL ». Avec `supportedLngs: ['fr','en']`, pour qu'une
   valeur parasite ne s'installe pas en `localStorage`.
2. **Le sélecteur de langue recharge la page** sur l'URL de l'autre préfixe.
   Ce n'est pas de la paresse : `AppRouter.tsx:101` calcule `basename` dans un
   `useMemo` à dépendances vides, donc figé au montage. Changer de préfixe sans
   rechargement laisserait le routeur avec un basename périmé et décalerait
   toutes les routes.
3. **`<html lang>`** réécrit par `inject()` côté serveur, aligné par un effet
   côté client.

Les `hreflang` sont alors vrais et sont posés **dans le HTML** en plus du
sitemap — une page atteinte par un lien externe annonce sa version anglaise.

## Liste blanche du `noindex`

Tout ce qui n'est ni dans `STATIC_PATHS` ni une fiche reçoit `noindex,follow`.
C'est le sens sûr : une page ajoutée demain est privée par défaut, l'exposer
demande un geste délibéré. Ça tient parce que la garde anti-dérive du sitemap
**oblige déjà** toute route nouvelle à atterrir dans l'une des trois listes.

Deux nuances :

- `/admin/` est déjà `Disallow` dans le `robots.txt` du Worker : le `noindex`
  n'y sera jamais lu. Sans importance, on ne fait pas d'exception.
- Les **alias** (`/lab/tot/`, `/social/archetype-nexus/`, `/power-station/`)
  reçoivent un `canonical` vers leur cible plutôt qu'un `noindex` : ça transfère
  le signal au lieu de le jeter.

## Rédaction : deux paliers

77 chemins × 2 champs × 2 langues = **308 chaînes**. C'est de la rédaction, pas
du code, et c'est le plus gros poste du chantier.

**Palier 1 — copie écrite à la main (32 pages)** : les pages qu'un inconnu peut
atteindre depuis un moteur et comprendre sans compte.

`/`, `/about/`, `/contact/`, `/privacy/`, `/pricing/`, `/sponsors/`,
`/support/`, `/explore/`, `/explore/market/`, `/explore/seichijunrei/`,
`/search/`, `/graph/`, `/graph/map/`, `/multiverse/catalog/`, `/games/hub/`,
`/akinetix/`, `/quiz-who/`, `/blindtest/`, `/covertest/`, `/undercover/`,
`/codemanga/`, `/emoji/`, `/daily-challenge/`, `/clubs/`, `/leaderboard/`,
`/achievements/`, `/social/transparency/`, `/social/open-data/`, `/lab/`,
`/research/papers/`, `/guide/archetypes/`, `/developer/`.

**Palier 2 — repli composé (45 pages, dont les 27 labs).** Le repli doit couvrir
100 % des chemins, donc il ne peut pas s'appuyer sur les libellés de navigation :
`SidebarDrawer` et `Footer` n'en déclarent qu'une trentaine, chevauchements
compris. Il est purement dérivé :

- **Titre** = dernier segment non vide du chemin, tirets remplacés par des
  espaces, mots capitalisés, puis `« … — Animetix »`.
  `/lab/liquid-neural-networks/` → `Liquid Neural Networks — Animetix`.
- **Description** = une phrase par **section**, lue dans `seo._fallback` et
  indexée sur le premier segment (`lab`, `game`, `games`, `social`, `explore`,
  `search`, `graph`, `research`, plus un défaut). Soit ~9 phrases × 2 langues,
  et non une seule phrase répétée 45 fois.

Chaque page garde ainsi un titre **distinct**, ce qui suffit à tuer le problème
des ~6 000 titres identiques ; les descriptions resteront proches à l'intérieur
d'une section et Google les réécrira souvent lui-même. Ajouter une clé plus tard
améliore une page sans rien casser.

Le mécanisme ne **dépend** donc jamais de la complétude de la table.

## Ce que ce chantier ne fait pas

- **Aucun pré-rendu, aucun SSR React.** Django injecte un fragment de `<head>` ;
  le corps de la page reste rendu par le client.
- **Pas de normalisation des URLs de fiches** en minuscules (§ Les fiches).
- **Pas d'`aggregateRating`** (§ Les fiches).
- **Personnages, staff et chapitres restent hors sitemap** — décision du
  2026-08-10, à rouvrir _après_ ce chantier, pas pendant.
- **Rien n'est soumis à la Search Console** : action externe, et de toute façon
  la prod répond 503 (facturation GCP fermée).

### Un asset à produire

`frontend/public/img/` ne contient rien au format Open Graph (1200×630) : que du
carré de favicon et des visuels de page. Sans lui, les partages de pages
statiques auront un titre et un texte mais pas de vignette. **Hypothèse
retenue** : dériver une image depuis `hero.png` et le logo pendant
l'implémentation, à remplacer si un visuel dédié est fourni. Les fiches, elles,
utilisent leur jaquette.

## Tests

**Python** — `tests/api/test_seo.py` :

1. Résolution : chemin statique, fiche, chemin inconnu, clé absente (repli).
2. Injection : bloc présent, **un seul** `<title>`, `lang` réécrit ; marqueur
   `</head>` introuvable → HTML servi intact.
3. Liste blanche : une route hors `STATIC_PATHS` rend `noindex`.
4. JSON-LD parsé, `@type` correct, champs requis présents, et assertion
   d'**absence** d'`aggregateRating`.
5. Garde de couverture des clés `seo` contre `STATIC_PATHS` — un seul sens
   (§ La table), deux langues.
6. Une fiche réelle : `og:title` porte le titre de l'œuvre, `og:image` sa jaquette.

**TypeScript** :

1. `<PageMeta>` retire bien les nœuds `data-seo="server"` — **vérifié par
   mutation**, pas par un `waitFor(mock appelé)` : dans ce dépôt celui-ci
   réussit au premier essai synchrone et n'a jamais rien prouvé.
2. Le détecteur de langue rend `fr` sur `/fr/x`, `en` sur `/en/x`, `fr` sur
   `/static/fr/x`, et le défaut hors préfixe.
3. Le sélecteur de langue recharge sur l'URL de l'autre préfixe.

**Les deux côtés** :

1. Une **fixture partagée** — une dizaine de couples (chemin, langue) → titre et
    description attendus — assertée par les deux suites. C'est le seul moyen que
    les deux résolveurs ne divergent pas en silence.

## Déploiement et vérification

Rien de nouveau : le web se déploie par `gh workflow run ci.yml -f
deploy_to_prod=true`, un push ne déploie jamais. Aucun geste Cloudflare ici (le
`robots.txt` du Worker ne change pas).

**La prod répond 503 depuis le 2026-08-03** (compte de facturation GCP fermé) :
rien ne partira avant sa réouverture. Vérifications le jour venu, _après_
déploiement :

```bash
curl.exe -s https://animetix.xyz/fr/explore/  | grep -c "<title>"     # 1, pas 2
curl.exe -s https://animetix.xyz/en/media/Anime/<id>/ | grep og:title  # titre de l'œuvre
```

Puis un passage dans le validateur de données structurées de Google et un
partage de test sur Discord.
