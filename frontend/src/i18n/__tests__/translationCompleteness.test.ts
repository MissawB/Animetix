import { describe, it, expect } from 'vitest';
import fs from 'node:fs';
import path from 'node:path';

/** Les composants appellent `t('cle', 'défaut français')`. Le défaut inline
 *  masque l'absence de traduction : la clé manquante rend le texte FRANÇAIS,
 *  y compris en anglais, et rien ne le signale — c'est ainsi que les ~25 clés
 *  du chantier catégories sont restées absentes des deux fichiers.
 *
 *  Ce test lit les appels réels plutôt que d'énumérer une liste à maintenir :
 *  la prochaine clé oubliée échoue toute seule. */

const SRC = path.resolve(__dirname, '../..');
const LOCALES = path.resolve(__dirname, '../../../public/locales');

// Namespaces couverts. Restreint volontairement à ceux dont on a vérifié
// qu'ils sont complets : élargir la liste est un travail en soi, et un test
// rouge dès son introduction n'aurait retenu aucune régression.
const NAMESPACES = ['library', 'reader'];

const collectSourceFiles = (dir: string): string[] =>
  fs.readdirSync(dir, { withFileTypes: true }).flatMap((entry) => {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) return entry.name === '__tests__' ? [] : collectSourceFiles(full);
    if (!/\.tsx?$/.test(entry.name)) return [];
    if (/\.(test|spec)\.tsx?$/.test(entry.name)) return [];
    return [full];
  });

const usedKeys = (namespace: string): Set<string> => {
  const pattern = new RegExp(`'${namespace}\\.([a-zA-Z_0-9]+)'`, 'g');
  const keys = new Set<string>();
  for (const file of collectSourceFiles(SRC)) {
    const text = fs.readFileSync(file, 'utf-8');
    for (const match of text.matchAll(pattern)) keys.add(match[1]);
  }
  return keys;
};

const loadNamespace = (lang: string, namespace: string): Record<string, string> =>
  JSON.parse(fs.readFileSync(path.join(LOCALES, lang, 'translation.json'), 'utf-8'))[namespace] ??
  {};

describe('translation completeness', () => {
  for (const namespace of NAMESPACES) {
    for (const lang of ['fr', 'en']) {
      it(`${lang}: every '${namespace}.*' key used in the code is translated`, () => {
        const missing = [...usedKeys(namespace)].filter(
          (key) => !(key in loadNamespace(lang, namespace)),
        );
        expect(missing.sort()).toEqual([]);
      });
    }

    it(`'${namespace}' has the same keys in fr and en`, () => {
      const fr = Object.keys(loadNamespace('fr', namespace)).sort();
      const en = Object.keys(loadNamespace('en', namespace)).sort();
      expect(en).toEqual(fr);
    });
  }
});
