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
