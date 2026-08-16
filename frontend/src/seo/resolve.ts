import { composeDescription, composeTitle, type SeoEntry, type SeoTable } from './table';

export interface ClientMetadata {
  title: string;
  description: string;
}

/** Routes dont les métadonnées viennent de données chargées : la page les
 *  possède, `PageMeta` s'efface. */
const DYNAMIC = [/^\/media\/[^/]+\/[^/]+\/$/, /^\/character\/[^/]+\/$/, /^\/staff\/[^/]+\/$/];

export const isDynamicRoute = (path: string): boolean => DYNAMIC.some((re) => re.test(path));

// Alias : même page qu'une route déjà déclarée. Miroir exact de
// `ALIASES` dans `backend/api/animetix/seo/resolver.py` — les deux doivent
// rester synchronisés à la main, ce fichier n'a aucun moyen de lire le dict
// Python. Une entrée qui diverge ici fait annoncer par React un titre
// composé (dernier segment du chemin) là où Django annonce déjà celui de la
// cible : contradiction serveur/client sur la même URL au montage.
export const ALIASES: Record<string, string> = {
  '/lab/tot/': '/lab/tree-of-thoughts/',
  '/social/archetype-nexus/': '/social/nexus/',
  '/power-station/': '/pricing/',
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
