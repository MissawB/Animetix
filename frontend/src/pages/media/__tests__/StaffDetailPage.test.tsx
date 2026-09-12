import '@testing-library/jest-dom';
import React from 'react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen } from '@testing-library/react';
import { MemoryRouter, Routes, Route } from 'react-router-dom';
import { QueryClientProvider, QueryClient } from '@tanstack/react-query';
import StaffDetailPage from '../StaffDetailPage';
import { apiClient } from '../../../utils/apiClient';

/**
 * Les « Actor » sont des acteurs TMDB en prises de vues réelles. La fiche
 * montre le portrait, la biographie et les titres `known_for` en mots (aucun
 * ne correspond à un film du catalogue). « Origine : Japon », « Influence
 * Nexus : High Tier », « Source certifiée Nexus » étaient codés en dur.
 */

vi.mock('../../../utils/apiClient', () => ({
  apiClient: vi.fn(),
}));

const mockedApiClient = vi.mocked(apiClient);

const renderAt = (route = '/staff/18897/') => {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={[route]}>
        <Routes>
          <Route path="/staff/:staffId/" element={<StaffDetailPage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
};

describe('StaffDetailPage', () => {
  beforeEach(() => {
    mockedApiClient.mockReset();
    document.title = '';
  });

  it('renders loading state', () => {
    mockedApiClient.mockReturnValue(new Promise(() => {}));
    const { container } = renderAt();
    expect(container.querySelector('.animate-pulse')).toBeTruthy();
  });

  it('dit « introuvable » sur une erreur', async () => {
    mockedApiClient.mockRejectedValue(new Error('404'));
    renderAt();
    expect(await screen.findByText(/Acteur introuvable/i)).toBeInTheDocument();
  });

  it('montre le portrait, la biographie et les titres en mots, pas en liens', async () => {
    mockedApiClient.mockResolvedValue({
      id: '18897',
      title: 'Jackie Chan',
      image: 'https://img/chan.jpg',
      description: 'Hong Kong actor.',
      media_type: 'Actor',
      known_for: ['Rush Hour', 'Police Story'],
    });
    renderAt();
    expect(
      await screen.findByRole('heading', { level: 1, name: 'Jackie Chan' }),
    ).toBeInTheDocument();
    expect(screen.getByText('Hong Kong actor.')).toBeInTheDocument();
    expect(screen.getByText('Rush Hour')).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: 'Rush Hour' })).toBeNull();
    expect(screen.getByText(/ACTEUR/)).toBeInTheDocument();
    expect(document.title).toBe('Jackie Chan — Animetix');
    expect(document.body.textContent).not.toMatch(/Seiyuu|Nexus|High Tier|Japon|Certifi/);
  });

  it('sans titres ni biographie, le dit en toutes lettres', async () => {
    mockedApiClient.mockResolvedValue({
      title: 'Shinichiro Watanabe',
      image: undefined,
      description: '',
      known_for: [],
    });
    renderAt();
    await screen.findByRole('heading', { level: 1, name: 'Shinichiro Watanabe' });
    expect(screen.getByText(/aucune biographie/)).toBeInTheDocument();
    expect(screen.getByText(/Aucun titre/)).toBeInTheDocument();
  });
});
