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

// Namespaces couverts. Élargir la liste est un travail en soi : un test rouge
// dès son introduction n'aurait retenu aucune régression, donc on ne l'ajoute
// qu'une fois le namespace rendu complet.
//
// `labs` ajouté le 2026-09-08, et il a fallu D'ABORD corriger ce fichier : le
// motif ne capturait qu'UN segment (`'ns.cle'`), alors que les 373 clés de
// `labs` sont IMBRIQUÉES (`'labs.audio.filter_all'`). Ajouté tel quel, ce
// namespace aurait rendu 0 clé utilisée, donc 0 manquante, donc un test VERT
// qui ne mesure rien — exactement le faux confort que ce garde existe pour
// éviter.
const NAMESPACES = ['library', 'reader', 'labs'];

const collectSourceFiles = (dir: string): string[] =>
  fs.readdirSync(dir, { withFileTypes: true }).flatMap((entry) => {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) return entry.name === '__tests__' ? [] : collectSourceFiles(full);
    if (!/\.tsx?$/.test(entry.name)) return [];
    if (/\.(test|spec)\.tsx?$/.test(entry.name)) return [];
    return [full];
  });

const usedKeys = (namespace: string): Set<string> => {
  const pattern = new RegExp(`'${namespace}\\.([a-zA-Z_0-9.]+)'`, 'g');
  const keys = new Set<string>();
  for (const file of collectSourceFiles(SRC)) {
    const text = fs.readFileSync(file, 'utf-8');
    for (const match of text.matchAll(pattern)) keys.add(match[1]);
  }
  return keys;
};

const loadNamespace = (lang: string, namespace: string): Record<string, unknown> =>
  JSON.parse(fs.readFileSync(path.join(LOCALES, lang, 'translation.json'), 'utf-8'))[namespace] ??
  {};

/** Résout un chemin pointé, et n'accepte qu'une CHAÎNE au bout.
 *
 *  `key in namespace` ne suffit plus : sur une clé imbriquée il rendrait
 *  toujours faux, et sur un chemin partiel (`audio`) il rendrait vrai pour un
 *  objet — donc « traduite » pour une section entière qui n'a aucun texte. */
const isTranslated = (namespace: Record<string, unknown>, key: string): boolean =>
  typeof key
    .split('.')
    .reduce<unknown>(
      (node, part) => (node == null ? undefined : (node as Record<string, unknown>)[part]),
      namespace,
    ) === 'string';

/** Toutes les feuilles d'un namespace, en chemins pointés. */
const flatKeys = (node: unknown, prefix = ''): string[] =>
  typeof node === 'string'
    ? [prefix]
    : node && typeof node === 'object'
      ? Object.entries(node as Record<string, unknown>).flatMap(([k, v]) =>
          flatKeys(v, prefix ? `${prefix}.${k}` : k),
        )
      : [];

describe('translation completeness', () => {
  for (const namespace of NAMESPACES) {
    for (const lang of ['fr', 'en']) {
      it(`${lang}: every '${namespace}.*' key used in the code is translated`, () => {
        const translations = loadNamespace(lang, namespace);
        const missing = [...usedKeys(namespace)].filter((key) => !isTranslated(translations, key));
        expect(missing.sort()).toEqual([]);
      });
    }

    it(`'${namespace}' has the same keys in fr and en`, () => {
      const fr = flatKeys(loadNamespace('fr', namespace)).sort();
      const en = flatKeys(loadNamespace('en', namespace)).sort();
      expect(en).toEqual(fr);
    });
  }
});
