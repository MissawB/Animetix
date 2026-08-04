import { describe, it, expect } from 'vitest';
import { groupSourcesByExtension } from '../sourceGrouping';
import type { Source } from '../../types';

const MD = 'eu.kanade.tachiyomi.extension.all.mangadex';

const src = (id: string, lang: string, pkg: string | null = MD, name = 'MangaDex'): Source => ({
  id,
  name,
  lang,
  pkg,
});

describe('groupSourcesByExtension', () => {
  // Les langues sont volontairement placées de sorte que la bonne réponse ne
  // soit JAMAIS la première de la liste : sinon « rendre la première » passerait
  // tous ces tests sans rien prouver.
  it('prefers the language of the application', () => {
    const sources = [src('1', 'de'), src('2', 'en'), src('3', 'fr'), src('4', 'es')];

    expect(groupSourcesByExtension(sources, 'fr').map((s) => s.id)).toEqual(['3']);
  });

  it('falls back to English when the application language is absent', () => {
    const sources = [src('1', 'de'), src('2', 'es'), src('3', 'en')];

    expect(groupSourcesByExtension(sources, 'fr').map((s) => s.id)).toEqual(['3']);
  });

  it('falls back to the all-languages variant when English is absent too', () => {
    const sources = [src('1', 'de'), src('2', 'all'), src('3', 'es')];

    expect(groupSourcesByExtension(sources, 'fr').map((s) => s.id)).toEqual(['2']);
  });

  // Dernier repli DÉTERMINISTE : le premier par ordre alphabétique de langue,
  // pas le premier reçu. Sans ça, deux chargements de la même liste dans un
  // ordre différent chercheraient dans des sources différentes.
  it('falls back to the alphabetically first language, not the first received', () => {
    const sources = [src('1', 'ru'), src('2', 'de'), src('3', 'ja')];

    expect(groupSourcesByExtension(sources, 'fr').map((s) => s.id)).toEqual(['2']);
  });

  it('matches the application language case-insensitively', () => {
    const sources = [src('1', 'en'), src('2', 'PT-BR')];

    expect(groupSourcesByExtension(sources, 'pt-br').map((s) => s.id)).toEqual(['2']);
  });

  // Symétrique du test précédent : la casse doit aussi être ignorée côté
  // `appLang`, pas seulement côté source. Le segment comparé ('FR') porte ici
  // la majuscule, contrairement à 'fr-FR' plus bas dont le `.split('-')[0]`
  // est déjà en minuscule et ne prouverait rien sur ce point précis.
  it('matches the application language case-insensitively when the case is on the app side', () => {
    const sources = [src('1', 'de'), src('2', 'fr')];

    expect(groupSourcesByExtension(sources, 'FR').map((s) => s.id)).toEqual(['2']);
  });

  // i18next rend volontiers `fr-FR` là où Suwayomi dit `fr`.
  it('matches a regional application tag against a base language', () => {
    const sources = [src('1', 'en'), src('2', 'fr')];

    expect(groupSourcesByExtension(sources, 'fr-FR').map((s) => s.id)).toEqual(['2']);
  });

  // L'inverse est INTERDIT : `es` ne doit pas élire `es-419`, qui est une
  // variante régionale que l'utilisateur n'a pas demandée. On retombe sur `en`.
  it('never promotes a regional variant for a base application language', () => {
    const sources = [src('1', 'en'), src('2', 'es-419')];

    expect(groupSourcesByExtension(sources, 'es').map((s) => s.id)).toEqual(['1']);
  });

  it('returns one source per extension, in order of first appearance', () => {
    const sources = [
      src('1', 'en'),
      src('2', 'fr'),
      src('3', 'fr', 'com.example.other', 'Autre'),
      src('4', 'en', 'com.example.other', 'Autre'),
    ];

    expect(groupSourcesByExtension(sources, 'fr').map((s) => s.id)).toEqual(['2', '3']);
  });

  // Une source sans `pkg` ne doit pas être écartée, ni fusionnée avec les autres
  // sources sans `pkg` : chacune est sa propre extension.
  it('keeps every source that has no package as its own entry', () => {
    const sources = [
      src('1', 'en'),
      src('2', 'localsourcelang', null, 'Local'),
      src('3', 'xx', null, 'Autre local'),
    ];

    expect(groupSourcesByExtension(sources, 'fr').map((s) => s.id)).toEqual(['1', '2', '3']);
  });

  it('returns an empty list for an empty input', () => {
    expect(groupSourcesByExtension([], 'fr')).toEqual([]);
  });
});
