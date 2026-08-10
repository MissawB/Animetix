# Sitemap XML — design

_2026-08-10_

## Le problème

Le site n'a aucun sitemap. Le `robots.txt` servi par le Worker Cloudflare
autorise tout sauf `/admin/` et `/api/`, mais ne déclare aucune URL : la
découverte repose entièrement sur le crawl des liens internes d'une SPA rendue
côté client, ce qui est le pire cas pour un moteur.

## Périmètre retenu

Pages publiques statiques **et** les œuvres les plus populaires du catalogue.
Personnages et acteurs sont exclus : ce sont les pages les plus fines du site
et le plus gros volume (41 Mo de données brutes pour les seuls personnages).
Le plafond est un setting, pas une constante enfouie — les ajouter plus tard
revient à changer un chiffre.

## Architecture

### Routing

Trois routes **hors `i18n_patterns`**, dans `animetix_project/urls.py`, à côté
de `healthz/` :

| URL | Vue |
|---|---|
| `/sitemap.xml` | `django.contrib.sitemaps.views.index` |
| `/sitemap-<section>.xml` | `django.contrib.sitemaps.views.sitemap`, nommée `django.contrib.sitemaps.views.sitemap` |

Le nom de la seconde route n'est pas décoratif : la vue d'index l'utilise dans
un `reverse()` pour fabriquer les liens vers les sections. La déclarer sous un
autre nom lève `NoReverseMatch`.

Le placement hors `i18n_patterns` est le point critique. La règle catch-all de
`animetix/urls/__init__.py` (`re_path(r"^(?!api/|static/|admin/).*$")`) vit à
l'intérieur des motifs i18n : une requête sur `/sitemap.xml` y serait redirigée
en 302 vers `/fr/sitemap.xml`, ce que Google lit comme « pas de sitemap ». C'est
exactement le mode de défaillance qui a fait sortir `robots.txt` et `ads.txt`
vers le Worker (cf. le commentaire de `scripts/deploy/cloudflare/animetix-proxy/src/index.js`).

`django.contrib.sitemaps` entre dans `INSTALLED_APPS` — le loader `APP_DIRS`
en a besoin pour trouver les gabarits XML.

Les deux vues sont enveloppées dans `cache_page(60 * 60 * 24)` : Redis en prod,
LocMem sinon (cf. `settings.py`). Un crawl ne doit pas déclencher 4 requêtes
catalogue à chaque passage.

### Les classes — `backend/api/animetix/sitemaps.py`

**`StaticViewSitemap`.** Les routes vivent dans React (`features/*/routes/*.tsx`),
pas dans l'URLconf Django : la liste est donc une constante Python explicite,
`STATIC_PATHS`, tenue à jour par un test de dérive (voir plus bas). Exclus :
`/admin/*`, `/dev/*`, `/error/*`, les pages qui exigent une session
(`/auth/settings/`, `/auth/usage/`, `/notifications/`, `/social/*` personnel),
les lobbies et salles paramétrées par `:roomCode`, et toute route à paramètre.

**`MediaSitemap`** paramétrée par `media_type`, sous-classée en
`AnimeSitemap` / `MangaSitemap` / `MovieSitemap` :

- `items()` = `MediaItem.objects.filter(media_type=…).order_by("-popularity", "external_id")[:SITEMAP_MEDIA_LIMIT]`,
  restreint par `.only()` aux trois colonnes utiles. Le second critère de tri
  rend l'ordre déterministe quand la popularité est à égalité (elle vaut `0.0`
  par défaut sur une grande partie du catalogue) — sans lui, deux requêtes
  consécutives peuvent rendre deux jeux d'œuvres différents.
- `location()` = `/{lang}/media/{media_type}/{external_id}/`, la forme que
  `MediaRoutes.tsx` sert et que `MediaDetailView` résout (`media_type` +
  `external_id`, pas la clé primaire).
- `lastmod` = `updated_at`.

### i18n

`i18n = True`, `alternates = True`, `x_default = True` sur toutes les classes.
Django itère alors les langues déclarées (`fr`, `en`) en activant chacune, et
ajoute les `<xhtml:link rel="alternate" hreflang="…">` croisés.

Subtilité : `i18n = True` ne préfixe **pas** l'URL toute seule. Le mécanisme
Django repose sur `reverse()` sous `translation.override(lang)` ; nos chemins
sont des littéraux React, pas des URLs nommées. Chaque `location()` construit
donc son préfixe à partir de `get_language()`. C'est correct parce que
`i18n_patterns` tourne avec `prefix_default_language=True` (valeur par défaut,
aucun kwarg dans `urls.py`) : `/fr/` est bien présent dans l'URL réelle, comme
le confirme `getBasename()` dans `AppRouter.tsx`.

`priority` décroissante (accueil 1.0, sections 0.8, fiches 0.6, légal 0.3).
Pas de `changefreq` : Google a publiquement cessé de le lire.

### Le domaine canonique

`django.contrib.sites` est dans `INSTALLED_APPS` avec `SITE_ID = 1`, mais
**aucun code applicatif ne lit la ligne `Site`** — elle porte donc encore le
`example.com` posé par la migration initiale de Django.

Or `sitemaps.views` construit ses URLs absolues via `get_current_site(request)`,
qui rend cette ligne dès que l'app `sites` est installée. Sans correction, le
sitemap déclarerait `https://example.com/fr/…` : Google rejette un sitemap dont
les URLs sont sur un autre hôte, donc **la totalité** du fichier serait ignorée.
La panne serait silencieuse — 200 OK, XML bien formé, zéro indexation.

Correctif : une data migration (`0063_site_domain`) qui écrit `domain` et `name`
depuis un nouveau setting `SITE_DOMAIN` (défaut `animetix.xyz`, surchargeable par
variable d'environnement). Elle est réversible et idempotente
(`update_or_create`). Effet de bord souhaitable : les futurs mails allauth
cesseront eux aussi de pointer vers `example.com`.

## Déploiement

Une ligne `Sitemap: https://animetix.xyz/sitemap.xml` dans `ROBOTS_TXT` du
Worker. Le Worker proxie déjà tout ce qu'il n'intercepte pas, donc
`/sitemap.xml` atteint Cloud Run sans changement.

**Deux gestes manuels, séparés** : `wrangler deploy` depuis
`scripts/deploy/cloudflare/animetix-proxy/` pour le `robots.txt`, et le
déploiement web habituel (`gh workflow run ci.yml -f deploy_to_prod=true`) pour
le sitemap lui-même. Un push ne déploie rien ici.

Le sitemap est inerte tant que le web n'est pas déployé : la route n'existera
pas en prod et `/sitemap.xml` retombera sur la redirection i18n. C'est le mode
« vert pour une fonctionnalité morte » déjà rencontré sur le brain — la
vérification post-déploiement est donc `curl -sI https://animetix.xyz/sitemap.xml`
et lire **200**, pas 302.

## Tests — `tests/api/test_sitemap.py`

1. `/sitemap.xml` rend **200 et non 302** — la régression la plus probable, et
   celle qu'aucun autre test n'attraperait.
2. Les URLs absolues portent `https://animetix.xyz` — garde contre le retour de
   `example.com`.
3. L'index liste les quatre sections.
4. `sitemap-static.xml` contient `/fr/explore/` **et** `/en/explore/` avec leurs
   `alternates`, et **aucune** URL `/admin/`, `/dev/` ou `:roomCode`.
5. `sitemap-anime.xml` sur fixtures : tri par popularité décroissante, plafond
   `SITEMAP_MEDIA_LIMIT` respecté, `lastmod` présent, pas de fuite d'un autre
   `media_type`.
6. **Garde anti-dérive** : un test qui parse les fichiers `features/*/routes/*.tsx`,
   extrait les `path="…"` littéraux et échoue si une route publique n'est ni dans
   `STATIC_PATHS` ni dans une liste d'exclusion explicite. Sans lui, la liste
   Python se périme dès la prochaine page ajoutée et personne ne le saura.

## Ce que ce chantier ne fait pas

Aucune page n'a de `<title>` ni de `<meta>` propre : tout le site sert le
`<title>Animetix - Quiz Anime &amp; Manga</title>` de `frontend/index.html`. Le
sitemap fera découvrir les URLs ; Google indexera 6 000 fiches au titre
identique. Le gain SEO réel demande un second chantier (métadonnées par route),
inscrit au TODO et hors périmètre ici.
