import { render, screen } from '@testing-library/react';
import { describe, it, expect, vi } from 'vitest';
import { CatalogPagination } from '../CatalogPagination';

const base = {
  page: 1,
  lastPage: 10,
  hasNextPage: true,
  onGoToPage: vi.fn(),
  onSeekLetter: vi.fn(),
};

describe('CatalogPagination — alphabet guard', () => {
  it('offers the A→Z bar when the source declares no sort', () => {
    render(<CatalogPagination {...base} showAlphabet />);
    expect(screen.getByRole('button', { name: 'M' })).toBeInTheDocument();
  });

  it('hides it when the source declares a sort', () => {
    // La barre fait une recherche BINAIRE supposant l'ordre alphabétique. Le
    // tri par défaut de MangaDex est « Relevance » : la garder cliquable
    // renverrait une page arbitraire sans le dire.
    render(<CatalogPagination {...base} showAlphabet={false} />);
    expect(screen.queryByRole('button', { name: 'M' })).toBeNull();
  });
});
