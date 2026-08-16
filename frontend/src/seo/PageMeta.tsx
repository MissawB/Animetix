import { useEffect, type FC } from 'react';
import { useLocation } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { DEFAULT_LANGUAGE } from './path';
import { resolvePageMetadata } from './resolve';
import { removeServerTags } from './serverTags';
import type { SeoTable } from './table';

/** Les deux seuls nœuds serveur que ce composant repose lui-même — voir
 *  `serverTags.ts` pour pourquoi la liste ne va pas au-delà. */
const OWNED_SERVER_SELECTORS = ['title', 'meta[name="description"]'];

/** `table` n'est injectée que par les tests ; en production elle vient d'i18next. */
export const PageMeta: FC<{ table?: SeoTable }> = ({ table }) => {
  const { pathname } = useLocation();
  const { i18n } = useTranslation();
  const lang = i18n.resolvedLanguage ?? DEFAULT_LANGUAGE;
  const resolved =
    table ?? ((i18n.getResourceBundle?.(lang, 'translation')?.seo ?? {}) as SeoTable);
  const meta = resolvePageMetadata(pathname, lang, resolved);

  useEffect(() => {
    document.documentElement.lang = lang;
  }, [lang]);

  useEffect(() => {
    // Après le rendu : nos balises sont posées avant que celles du serveur
    // ne partent, donc le document n'est jamais sans `<title>`. On ne retire
    // que ce qu'on repose nous-mêmes (titre, description) — le reste des
    // balises serveur (canonical, hreflang, OG, Twitter, JSON-LD) survit.
    if (meta) removeServerTags(OWNED_SERVER_SELECTORS);
  }, [meta, pathname]);

  if (!meta) return null;
  return (
    <>
      <title>{meta.title}</title>
      <meta name="description" content={meta.description} />
    </>
  );
};
