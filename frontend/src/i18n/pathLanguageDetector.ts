import type { CustomDetector } from 'i18next-browser-languagedetector';
import { languageFromPath } from '../seo/path';

/** L'URL fait foi : sans ce détecteur, `navigator` passe avant `path` dans
 *  l'ordre par défaut d'i18next, et `/fr/` comme `/en/` servent la langue du
 *  navigateur — ce qui rendrait tout `hreflang` mensonger. */
export const pathLanguageDetector: CustomDetector = {
  name: 'appPath',
  lookup: () => languageFromPath(window.location.pathname),
};
