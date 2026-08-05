import { describe, it, expect } from 'vitest';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { isSearchButtonDisabled, isSearchSubmitBlocked } from '../searchSubmitGuard';

const state = (over: Partial<Parameters<typeof isSearchSubmitBlocked>[0]> = {}) => ({
  globalSearch: false,
  loadingSources: false,
  sourceCount: 2,
  loadingMangas: false,
  ...over,
});

describe('isSearchButtonDisabled', () => {
  it('disables in mono-source mode while the catalogue is loading', () => {
    // Comportement inchangé depuis avant la branche : le spinner du bouton
    // (voir CatalogToolbar) annonce une requête réellement en vol.
    expect(isSearchButtonDisabled(state({ loadingMangas: true }))).toBe(true);
  });

  it('does not disable in multi-source mode while the mono catalogue is loading', () => {
    // Le cœur du bug d'origine : `loadingMangas` décrit le catalogue
    // mono-source (3,4 s au montage sur MangaDex), qui n'a rien à bloquer en
    // multi-source, où l'éventail ne le consomme pas.
    expect(isSearchButtonDisabled(state({ globalSearch: true, loadingMangas: true }))).toBe(false);
  });

  it('disables in multi-source mode while the sources are loading', () => {
    expect(isSearchButtonDisabled(state({ globalSearch: true, loadingSources: true }))).toBe(true);
  });

  it('disables in multi-source mode when no source is installed', () => {
    expect(isSearchButtonDisabled(state({ globalSearch: true, sourceCount: 0 }))).toBe(true);
  });

  it('does not disable in mono-source mode when no source is loaded', () => {
    // Le mode mono-source ne connaît pas ce garde : l'absence de source s'y
    // voit déjà dans le sélecteur (« Aucune source installée »).
    expect(isSearchButtonDisabled(state({ sourceCount: 0, loadingSources: true }))).toBe(false);
  });
});

describe('isSearchSubmitBlocked', () => {
  // La régression corrigée ici : l'unification avait fait retomber la
  // soumission clavier mono-source sur `loadingMangas`, alors qu'avant la
  // branche elle partait `void handleSearch(e)`, sans aucun garde. Ce test
  // rougit si `loadingMangas` revient bloquer la soumission mono-source.
  it('does not block in mono-source mode while the catalogue is loading', () => {
    expect(isSearchSubmitBlocked(state({ loadingMangas: true }))).toBe(false);
  });

  it('does not block in multi-source mode while the mono catalogue is loading', () => {
    expect(isSearchSubmitBlocked(state({ globalSearch: true, loadingMangas: true }))).toBe(false);
  });

  it('blocks in multi-source mode while the sources are loading', () => {
    expect(isSearchSubmitBlocked(state({ globalSearch: true, loadingSources: true }))).toBe(true);
  });

  it('blocks in multi-source mode when no source is installed', () => {
    expect(isSearchSubmitBlocked(state({ globalSearch: true, sourceCount: 0 }))).toBe(true);
  });

  it('does not block in mono-source mode when no source is loaded', () => {
    // Le mode mono-source ne connaît pas ce garde : l'absence de source s'y
    // voit déjà dans le sélecteur (« Aucune source installée »).
    expect(isSearchSubmitBlocked(state({ sourceCount: 0, loadingSources: true }))).toBe(false);
  });
});

// Le bouton et la soumission clavier ont déjà divergé une fois, silencieusement,
// puis une seconde fois dans l'autre sens (voir plus haut). Ce test échoue si
// l'un des deux consommateurs réécrit la RÈGLE MULTI-SOURCE chez lui au lieu
// d'appeler le prédicat partagé — c'est la seule partie que les deux décisions
// ont en commun.
describe('la règle multi-source ne vit qu à un seul endroit', () => {
  const read = (relative: string) =>
    readFileSync(fileURLToPath(new URL(relative, import.meta.url)), 'utf8');

  const CONSUMERS = [
    ['CatalogToolbar', '../../components/CatalogToolbar.tsx', 'isSearchButtonDisabled'],
    ['TachideskExplorerPage', '../../../TachideskExplorerPage.tsx', 'isSearchSubmitBlocked'],
  ] as const;

  it.each(CONSUMERS)('%s calls the shared predicate', (_name, path, predicate) => {
    expect(read(path)).toContain(predicate);
  });

  it.each(CONSUMERS)('%s does not re-implement the source condition', (_name, path) => {
    // Les deux copies s'écrivaient `loadingSources || sources.length === 0`.
    // On vise ce `loadingSources ||` : `sources.length === 0 && !loadingSources`
    // (le libellé « Aucune source installée » du sélecteur) reste légitime.
    expect(read(path)).not.toMatch(/loadingSources \|\|/);
  });
});
