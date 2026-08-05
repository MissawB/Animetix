import { render, screen } from '@testing-library/react';
import { describe, it, expect, vi } from 'vitest';
import { CatalogToolbar } from '../CatalogToolbar';

const base = {
  sources: [],
  selectedSource: '',
  searchQuery: '',
  loadingSources: false,
  loadingMangas: false,
  activeFilterCount: 0,
  globalSearch: false,
  onSourceChange: vi.fn(),
  onSearchQueryChange: vi.fn(),
  onSubmit: vi.fn(),
  onOpenFilters: vi.fn(),
  onToggleGlobalSearch: vi.fn(),
};

describe('CatalogToolbar — filters availability', () => {
  it('keeps the Filtres button enabled when the filter tree is available', () => {
    render(<CatalogToolbar {...base} filtersUnavailable={false} />);
    expect(screen.getByRole('button', { name: /Filtres/ })).toBeEnabled();
  });

  it('disables the Filtres button and explains why when the source is unreachable', () => {
    // La modale disait déjà « source injoignable » ; le bouton doit le dire
    // aussi, sinon un clic ouvre une modale sur un arbre qu'on sait absent.
    render(<CatalogToolbar {...base} filtersUnavailable />);
    const button = screen.getByRole('button', { name: /Filtres/ });
    expect(button).toBeDisabled();
    expect(button).toHaveAttribute('title', expect.stringMatching(/injoignable/i));
  });
});

describe('CatalogToolbar — global search toggle', () => {
  it('disables the source select and the Filtres button once global search is on', () => {
    // Ni l'un ni l'autre n'a de sens en multi-source : le sélecteur ne
    // choisirait qu'une source parmi celles interrogées, et « Filtres »
    // appliquerait un arbre qui n'appartient qu'à la source sélectionnée.
    render(<CatalogToolbar {...base} filtersUnavailable={false} globalSearch />);

    expect(screen.getByLabelText(/Source Suwayomi/i)).toBeDisabled();
    expect(screen.getByRole('button', { name: /Filtres/ })).toBeDisabled();
  });

  it('keeps them enabled when global search is off', () => {
    render(<CatalogToolbar {...base} filtersUnavailable={false} globalSearch={false} />);

    expect(screen.getByLabelText(/Source Suwayomi/i)).toBeEnabled();
    expect(screen.getByRole('button', { name: /Filtres/ })).toBeEnabled();
  });
});

describe('CatalogToolbar — Scanner guard in global search', () => {
  // Sans ce garde, lancer l'éventail avant que `/sources/` ait répondu groupe
  // un tableau vide (`groupSourcesByExtension([])`) : aucune section ne se
  // peuple, et rien ne relance la recherche à l'arrivée des sources — une
  // impasse pour l'utilisateur (voir GlobalSearchResults, qui suppose que
  // « sections vide » ne signifie que « pas encore cherché »).
  it('disables Scanner in global search while sources are still loading', () => {
    render(<CatalogToolbar {...base} filtersUnavailable={false} globalSearch loadingSources />);

    expect(screen.getByRole('button', { name: /scanner/i })).toBeDisabled();
  });

  // Le fixture de base a `sources: []` : sans un cas avec une source déjà
  // présente, `loadingSources` n'est jamais isolé de `sources.length === 0`
  // (les deux sont vrais à la fois dans le test ci-dessus), et retirer
  // `loadingSources ||` du garde laisserait tout vert.
  it('disables Scanner in global search while sources are loading, even with a source already present', () => {
    render(
      <CatalogToolbar
        {...base}
        filtersUnavailable={false}
        globalSearch
        sources={[{ id: '1', name: 'MangaDex', lang: 'en' }]}
        loadingSources
      />,
    );

    expect(screen.getByRole('button', { name: /scanner/i })).toBeDisabled();
  });

  it('disables Scanner in global search when no source is installed', () => {
    render(
      <CatalogToolbar
        {...base}
        filtersUnavailable={false}
        globalSearch
        sources={[]}
        loadingSources={false}
      />,
    );

    expect(screen.getByRole('button', { name: /scanner/i })).toBeDisabled();
  });

  it('keeps Scanner enabled in global search once sources are loaded', () => {
    render(
      <CatalogToolbar
        {...base}
        filtersUnavailable={false}
        globalSearch
        sources={[{ id: '1', name: 'MangaDex', lang: 'en' }]}
        loadingSources={false}
      />,
    );

    expect(screen.getByRole('button', { name: /scanner/i })).toBeEnabled();
  });

  it('does not gate Scanner on source loading in mono-source mode', () => {
    // Le garde n'a de sens qu'en multi-source : en mono-source, l'absence de
    // source se voit déjà dans le sélecteur (« Aucune source installée »).
    render(
      <CatalogToolbar {...base} filtersUnavailable={false} globalSearch={false} loadingSources />,
    );

    expect(screen.getByRole('button', { name: /scanner/i })).toBeEnabled();
  });

  // Constat résiduel : l'unification du garde du bouton avec celui de la
  // soumission clavier ne doit PAS faire perdre au bouton son propre garde
  // mono-source (`loadingMangas`), qui existait déjà avant la branche. Ce
  // test rougit si `loadingMangas` disparaît du garde du bouton.
  it('keeps Scanner disabled in mono-source mode while the catalogue is loading', () => {
    render(
      <CatalogToolbar {...base} filtersUnavailable={false} globalSearch={false} loadingMangas />,
    );

    // Le spinner remplace le libellé « Scanner » pendant le chargement (voir
    // plus haut) : son nom accessible disparaît avec lui, d'où le repérage
    // par position — seuls deux boutons existent ici, Scanner puis Filtres.
    expect(screen.getAllByRole('button')[0]).toBeDisabled();
  });
});
