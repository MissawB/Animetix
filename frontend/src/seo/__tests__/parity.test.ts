import { describe, expect, it } from 'vitest';
import fs from 'node:fs';
import path from 'node:path';
import { ALIASES, resolvePageMetadata } from '../resolve';
import type { SeoEntry, SeoTable } from '../table';

/** Le MÊME fichier que `tests/api/test_seo_coverage.py`. Sans ce contrat
 *  commun, les deux résolveurs peuvent diverger sans que rien ne rougisse :
 *  chacun a sa suite, chacune passe, et le serveur annonce autre chose que le
 *  client sur la même URL. */
const FIXTURE = path.resolve(__dirname, '../../../../tests/fixtures/seo_expectations.json');
const LOCALES = path.resolve(__dirname, '../../../public/locales');

interface FixtureCase {
  path: string;
  lang: string;
  title?: string;
  robots?: string;
  canonical?: string;
  fallback_section?: string;
}

const cases = JSON.parse(fs.readFileSync(FIXTURE, 'utf-8')).cases as FixtureCase[];

const tableFor = (lang: string): SeoTable =>
  JSON.parse(fs.readFileSync(path.join(LOCALES, lang, 'translation.json'), 'utf-8')).seo;

describe('parite des resolveurs', () => {
  const titled = cases.filter((c) => c.title);

  it.each(titled)('$path ($lang) rend le meme titre que Python', (testCase) => {
    const meta = resolvePageMetadata(testCase.path, testCase.lang, tableFor(testCase.lang));
    expect(meta?.title).toBe(testCase.title);
  });

  // Volet description : le repli n'est jamais épinglé sur sa prose (elle
  // évolue) mais sur la SECTION `_fallback` choisie — exactement ce que
  // `test_the_shared_fixture_matches_the_python_resolver` asserte côté Python.
  const sectioned = cases.filter((c) => c.fallback_section !== undefined);

  it.each(sectioned)(
    '$path ($lang) tire sa description de la section _fallback.$fallback_section',
    (testCase) => {
      const table = tableFor(testCase.lang);
      const meta = resolvePageMetadata(testCase.path, testCase.lang, table);
      const fallback = (table._fallback ?? {}) as Record<string, string>;
      expect(meta?.description).toBe(fallback[testCase.fallback_section as string]);
    },
  );

  it('lit la copie ecrite depuis la meme table que Django', () => {
    const meta = resolvePageMetadata('/explore/', 'fr', tableFor('fr'));
    expect(meta?.title).toBe((tableFor('fr')['/explore/'] as SeoEntry).title);
    expect(meta?.title).not.toBe('Explore — Animetix'); // pas le repli
  });

  it('les deux langues ne rendent pas la meme copie', () => {
    const fr = resolvePageMetadata('/explore/', 'fr', tableFor('fr'));
    const en = resolvePageMetadata('/explore/', 'en', tableFor('en'));
    expect(fr?.title).not.toBe(en?.title);
  });

  // AJOUT DE PÉRIMÈTRE : le résolveur Python connaît des alias
  // (`animetix.seo.resolver.ALIASES`) que react-router ne traverse jamais —
  // une page alias chargée à froid doit rendre le même titre que sa cible,
  // sinon Django et React se contredisent sur la même URL après montage.
  describe('alias (perimetre ajoute vs. brief)', () => {
    it.each(Object.entries(ALIASES))(
      '%s rend le meme titre et la meme description que sa cible %s',
      (aliasPath, targetPath) => {
        const table = tableFor('fr');
        const aliasMeta = resolvePageMetadata(aliasPath, 'fr', table);
        const targetMeta = resolvePageMetadata(targetPath, 'fr', table);
        expect(aliasMeta?.title).toBe(targetMeta?.title);
        expect(aliasMeta?.description).toBe(targetMeta?.description);
      },
    );
  });
});
