import i18n from 'i18next';
import { initReactI18next } from 'react-i18next';
import LanguageDetector from 'i18next-browser-languagedetector';
import HttpApi from 'i18next-http-backend';
import { pathLanguageDetector } from './pathLanguageDetector';
import { DEFAULT_LANGUAGE, LANGUAGES } from '../seo/path';

const detector = new LanguageDetector();
detector.addDetector(pathLanguageDetector);

i18n
  .use(HttpApi)
  .use(detector)
  .use(initReactI18next)
  .init({
    fallbackLng: DEFAULT_LANGUAGE,
    supportedLngs: [...LANGUAGES],
    load: 'languageOnly',
    debug: false,
    detection: {
      // `appPath` en tête : l'URL décide, le reste ne sert qu'à la racine.
      order: ['appPath', 'localStorage', 'navigator'],
      caches: ['localStorage'],
    },
    interpolation: {
      escapeValue: false,
    },
    backend: {
      loadPath: '/static/locales/{{lng}}/translation.json',
    },
  });

export default i18n;
