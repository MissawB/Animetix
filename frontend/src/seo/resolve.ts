import { composeDescription, composeTitle, type SeoEntry, type SeoTable } from './table';

export interface ClientMetadata {
  title: string;
  description: string;
}

/** Routes dont les métadonnées viennent de données chargées : la page les
 *  possède, `PageMeta` s'efface. */
const DYNAMIC = [/^\/media\/[^/]+\/[^/]+\/$/, /^\/character\/[^/]+\/$/, /^\/staff\/[^/]+\/$/];

export const isDynamicRoute = (path: string): boolean => DYNAMIC.some((re) => re.test(path));

export const resolvePageMetadata = (
  path: string,
  _lang: string,
  table: SeoTable,
): ClientMetadata | null => {
  if (isDynamicRoute(path)) return null;
  const entry = table[path] as SeoEntry | undefined;
  if (entry?.title && entry?.description) {
    return { title: entry.title, description: entry.description };
  }
  const description = composeDescription(path, table);
  // Pas d'entrée exacte et rien à composer (table vide — ex. le bundle
  // i18next n'est pas encore arrivé) : une description vide n'est jamais une
  // sortie légitime. Rendre `null` laisse `PageMeta` s'effacer et laisse donc
  // intactes les balises que le serveur avait posées pour cette URL, plutôt
  // que d'écraser une description juste par `content=""`.
  if (!description) return null;
  return { title: composeTitle(path), description };
};
