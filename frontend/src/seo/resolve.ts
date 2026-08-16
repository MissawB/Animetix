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
  return { title: composeTitle(path), description: composeDescription(path, table) };
};
