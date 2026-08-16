/**
 * Où vit la langue dans une URL — définition unique.
 *
 * Le détecteur i18next intégré (`lookupFromPathIndex`) ne convient pas : il lit
 * le premier segment, or en développement le chemin est `/static/fr/…` et le
 * premier segment vaut `static`. `basenameFromPath` ci-dessous consomme cette
 * même définition pour le basename du routeur (`AppRouter`).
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

/**
 * Basename du routeur pour un chemin donné. Reproduit à l'identique
 * l'ancien `getBasename()` d'AppRouter, bug compris : `startsWith('/static')`
 * n'exige pas de frontière après « static » (ex. `/staticxyz/en/…` est
 * traité comme un préfixe `/static` valide). Préservé tel quel — signalé,
 * pas corrigé en passant.
 */
export const basenameFromPath = (pathname: string): string => {
  if (pathname.startsWith('/static')) {
    const parts = pathname.split('/');
    const candidate = parts[2];
    return parts.length > 2 && (LANGUAGES as readonly string[]).includes(candidate)
      ? `/static/${candidate}`
      : '/static';
  }
  const lang = languageFromPath(pathname);
  return lang ? `/${lang}` : '';
};
