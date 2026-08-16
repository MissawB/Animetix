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
  //
  // Titre et description sont deux `it` séparés à dessein : vitest arrête un
  // test à sa première assertion en échec, donc les regrouper dans un seul
  // `it('...titre et description...')` masquerait silencieusement la
  // seconde assertion dès que la première échoue (constaté par mutation :
  // voir task-11-report.md, fix round 1).
  describe('alias (perimetre ajoute vs. brief)', () => {
    it.each(Object.entries(ALIASES))(
      '%s rend le meme titre que sa cible %s',
      (aliasPath, targetPath) => {
        const table = tableFor('fr');
        const aliasMeta = resolvePageMetadata(aliasPath, 'fr', table);
        const targetMeta = resolvePageMetadata(targetPath, 'fr', table);
        expect(aliasMeta?.title).toBe(targetMeta?.title);
      },
    );

    // Vacant AUJOURD'HUI et annoncé comme tel : `composeDescription` classe
    // par le PREMIER segment du chemin, donc chaque paire alias/cible tombe
    // déjà sur la même section `_fallback` (ex. `/lab/tot/` et
    // `/lab/tree-of-thoughts/` -> "lab") même SANS résolution d'alias — cette
    // assertion ne peut donc rien attraper tant qu'aucune des trois cibles
    // n'a de copie rédigée dans la table (aujourd'hui aucune ne l'a). Elle
    // devient discriminante dès qu'une cible obtient une entrée explicite
    // {title, description} — /pricing/ à la tâche suivante — puisqu'alors
    // seule la résolution d'alias fait lire cette entrée plutôt que
    // retomber sur le repli composé. Gardée séparément pour attraper cette
    // régression future sans dépendre d'un réordonnancement d'assertions.
    it.each(Object.entries(ALIASES))(
      '%s rend la meme description que sa cible %s (vacant tant que la cible compose)',
      (aliasPath, targetPath) => {
        const table = tableFor('fr');
        const aliasMeta = resolvePageMetadata(aliasPath, 'fr', table);
        const targetMeta = resolvePageMetadata(targetPath, 'fr', table);
        expect(aliasMeta?.description).toBe(targetMeta?.description);
      },
    );

    // Preuve que la résolution d'alias sert bien la description de la
    // CIBLE (pas seulement son titre) : table fabriquée avec une entrée
    // explicite, indépendante de l'état actuel de la copie rédigée. Ce test
    // mord aujourd'hui — contrairement au précédent — et c'est lui qui donne
    // la preuve de mutation pour le volet description.
    it('sert la description de la cible quand celle-ci a une entree explicite (preuve independante de la copie reelle)', () => {
      const table: SeoTable = {
        '/pricing/': { title: 'Titre Pricing', description: 'Description Pricing' },
      };
      const meta = resolvePageMetadata('/power-station/', 'fr', table);
      expect(meta).toEqual({ title: 'Titre Pricing', description: 'Description Pricing' });
    });
  });

  // AJOUT DE PÉRIMÈTRE : deux entrées réelles de `STATIC_PATHS`
  // (`/media/manga/library/`, `/media/manga/offline/`) ont la FORME d'une
  // fiche d'œuvre (`/media/<type>/<id>/`). Sans l'exception posée dans
  // `resolve.ts`, le motif DYNAMIC les classe comme « possédées par la page
  // » : `resolvePageMetadata` rend `null`, `PageMeta` s'efface, et la tête
  // perd son titre après une navigation interne vers l'une d'elles — même
  // collision que celle déjà réglée côté Python (STATIC_PATHS vérifié avant
  // MEDIA_PATH_RE dans `resolver.py`).
  describe('collision fiche/statique (perimetre ajoute vs. brief)', () => {
    it.each(['/media/manga/library/', '/media/manga/offline/'])(
      '%s resout vers un titre compose, pas vers null',
      (staticPath) => {
        const meta = resolvePageMetadata(staticPath, 'fr', tableFor('fr'));
        expect(meta).not.toBeNull();
        expect(meta?.title).toBeTruthy();
      },
    );
  });
});
