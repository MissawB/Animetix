/**
 * Où vit la langue dans une URL — définition unique.
 *
 * Le détecteur i18next intégré (`lookupFromPathIndex`) ne convient pas : il lit
 * le premier segment, or en développement le chemin est `/static/fr/…` et le
 * premier segment vaut `static`. Ce motif est le même que celui de
 * `getBasename()` dans AppRouter.
 */
export const LANGUAGES = ['fr', 'en'] as const;
export type Language = (typeof LANGUAGES)[number];
export const DEFAULT_LANGUAGE: Language = 'fr';

const PREFIX = /^(\/static)?\/(fr|en)(?=\/|$)/;

export const languageFromPath = (pathname: string): Language | undefined =>
  (PREFIX.exec(pathname)?.[2] as Language | undefined) ?? undefined;

export const stripLanguage = (pathname: string): string => {
  const match = PREFIX.exec(pathname);
  if (!match) return pathname || '/';
  return pathname.slice(match[0].length) || '/';
};

export const swapLanguage = (pathname: string, code: Language): string => {
  const match = PREFIX.exec(pathname);
  const base = match?.[1] ?? '';
  const rest = stripLanguage(pathname);
  return `${base}/${code}${rest === '/' ? '/' : rest}`;
};
