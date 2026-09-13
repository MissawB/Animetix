import { composeDescription, composeTitle, type SeoEntry, type SeoTable } from './table';

export interface ClientMetadata {
  title: string;
  description: string;
}

/** Routes dont les métadonnées viennent de données chargées : la page les
 *  possède, `PageMeta` s'efface. */
const DYNAMIC = [/^\/media\/[^/]+\/[^/]+\/$/, /^\/character\/[^/]+\/$/, /^\/staff\/[^/]+\/$/];

// Chemins qui ont la FORME d'une fiche d'œuvre (`/media/<type>/<id>/`) mais
// sont en réalité des pages statiques réelles, servies par MangaLibraryPage
// et OfflineMangaPage. Sans cette exception, le motif DYNAMIC ci-dessus les
// classerait comme « possédées par la page » : `resolvePageMetadata`
// rendrait `null`, `PageMeta` s'effacerait, et la tête perdrait tout titre
// après une navigation interne vers l'une d'elles (ni serveur ni client ne
// posent plus rien). Même collision que celle documentée dans
// `backend/api/animetix/seo/resolver.py` (STATIC_PATHS vérifié avant
// MEDIA_PATH_RE) ; ce côté-ci n'avait jamais reçu le correctif. Liste tenue
// à la main des deux côtés, vérifiée par `test_seo_alias_parity.py`
// (`test_ts_media_shaped_static_paths_match_the_ones_that_actually_collide`),
// qui la recalcule côté Python plutôt que de la recopier — elle ne peut donc
// pas se périmer si une nouvelle page statique en forme de fiche apparaît.
const STATIC_PATHS_SHAPED_LIKE_MEDIA = new Set<string>([
  '/media/manga/library/',
  '/media/manga/offline/',
]);

export const isDynamicRoute = (path: string): boolean =>
  !STATIC_PATHS_SHAPED_LIKE_MEDIA.has(path) && DYNAMIC.some((re) => re.test(path));

// Alias : même page qu'une route déjà déclarée. Miroir exact de
// `ALIASES` dans `backend/api/animetix/seo/resolver.py` — les deux doivent
// rester synchronisés à la main, ce fichier n'a aucun moyen de lire le dict
// Python. Une entrée qui diverge ici fait annoncer par React un titre
// composé (dernier segment du chemin) là où Django annonce déjà celui de la
// cible : contradiction serveur/client sur la même URL au montage. La garde
// anti-dérive `tests/api/test_seo_alias_parity.py` relit CE fichier depuis
// Python (au regex, comme `test_sitemap.py` relit les routes React) et fait
// échouer la suite si les deux dicts divergent.
export const ALIASES: Record<string, string> = {
  '/lab/tot/': '/lab/tree-of-thoughts/',
  '/social/archetype-nexus/': '/social/nexus/',
  '/power-station/': '/pricing/',
  '/search/expert-nexus/': '/search/',
  '/lab/forge-hub/': '/lab/',
  '/lab/cognition-hub/': '/lab/',
};

export const resolvePageMetadata = (
  path: string,
  _lang: string,
  table: SeoTable,
): ClientMetadata | null => {
  const target = ALIASES[path] ?? path;
  if (isDynamicRoute(target)) return null;
  const entry = table[target] as SeoEntry | undefined;
  if (entry?.title && entry?.description) {
    return { title: entry.title, description: entry.description };
  }
  const description = composeDescription(target, table);
  // Pas d'entrée exacte et rien à composer (table vide — ex. le bundle
  // i18next n'est pas encore arrivé) : une description vide n'est jamais une
  // sortie légitime. Rendre `null` laisse `PageMeta` s'effacer et laisse donc
  // intactes les balises que le serveur avait posées pour cette URL, plutôt
  // que d'écraser une description juste par `content=""`.
  if (!description) return null;
  return { title: composeTitle(target), description };
};
