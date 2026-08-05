import { describe, it, expect } from 'vitest';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { isSearchSubmitBlocked } from '../searchSubmitGuard';

const state = (over: Partial<Parameters<typeof isSearchSubmitBlocked>[0]> = {}) => ({
  globalSearch: false,
  loadingSources: false,
  sourceCount: 2,
  loadingMangas: false,
  ...over,
});

describe('isSearchSubmitBlocked', () => {
  it('blocks in mono-source mode while the catalogue is loading', () => {
    expect(isSearchSubmitBlocked(state({ loadingMangas: true }))).toBe(true);
  });

  // Le cœur du bug : `loadingMangas` décrit le catalogue mono-source (3,4 s au
  // montage sur MangaDex). En multi-source, il bloquait un clic que rien ne
  // rejouait, pendant qu'Entrée passait — deux commandes équivalentes, deux
  // comportements opposés à la même seconde.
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

// Le bouton et la soumission clavier ont déjà divergé une fois, silencieusement.
// Ce test échoue si l'un des deux consommateurs réécrit la condition chez lui
// au lieu d'appeler le prédicat partagé.
describe('le garde de soumission ne vit qu à un seul endroit', () => {
  const read = (relative: string) =>
    readFileSync(fileURLToPath(new URL(relative, import.meta.url)), 'utf8');

  const CONSUMERS = [
    ['CatalogToolbar', '../../components/CatalogToolbar.tsx'],
    ['TachideskExplorerPage', '../../../TachideskExplorerPage.tsx'],
  ] as const;

  it.each(CONSUMERS)('%s calls the shared predicate', (_name, path) => {
    expect(read(path)).toContain('isSearchSubmitBlocked');
  });

  it.each(CONSUMERS)('%s does not re-implement the source condition', (_name, path) => {
    // Les deux copies s'écrivaient `loadingSources || sources.length === 0`.
    // On vise ce `loadingSources ||` : `sources.length === 0 && !loadingSources`
    // (le libellé « Aucune source installée » du sélecteur) reste légitime.
    expect(read(path)).not.toMatch(/loadingSources \|\|/);
  });
});
