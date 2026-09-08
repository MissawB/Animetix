import { render, screen, waitFor } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import React from 'react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { apiClient } from '../../../utils/apiClient';
import LoreWorldMapPage from '../LoreWorldMapPage';

vi.mock('../../../utils/apiClient', () => ({ apiClient: vi.fn() }));
const mockedApiClient = vi.mocked(apiClient);

const renderPage = () => {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <LoreWorldMapPage />
    </QueryClientProvider>,
  );
};

describe('LoreWorldMapPage', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('maps the communities returned by the API', async () => {
    mockedApiClient.mockResolvedValue([
      { id: 'community_0', name: 'Communauté Anime', summary: 'Un résumé.', entities: ['Naruto'] },
    ]);

    renderPage();

    // The territory is labelled on the plate, and its dossier opens by default,
    // listing its works (the summary is intentionally not shown in the dossier).
    expect(await screen.findAllByText('Communauté Anime')).not.toHaveLength(0);
    expect(screen.getByText('Naruto')).toBeInTheDocument();
  });

  it('sizes a territory by its entity count (area encodes weight)', async () => {
    mockedApiClient.mockResolvedValue([
      { id: 'a', name: 'Petit', summary: 's', entities: ['e1'] },
      {
        id: 'b',
        name: 'Grand',
        summary: 's',
        entities: Array.from({ length: 16 }, (_, i) => `e${i}`),
      },
    ]);

    renderPage();

    await screen.findByRole('button', { name: /Grand — 16 entités/i });
    expect(screen.getByRole('button', { name: /Petit — 1 entités/i })).toBeInTheDocument();
  });

  it('shows a survey-in-progress state instead of crashing while the map is built', async () => {
    // The backend answers 202 {"status": "generating"} while the map is being
    // rebuilt. apiClient treats 2xx as success, so the page receives an OBJECT
    // where it expects an array — this used to blow up the error boundary with
    // "e?.map is not a function" (prod crash on /fr/graph/map/).
    mockedApiClient.mockResolvedValue({ status: 'generating' });

    renderPage();

    await waitFor(() => {
      expect(screen.getAllByText(/relevé en cours/i).length).toBeGreaterThan(0);
    });
  });

  it('does not crash when the API returns an unexpected shape', async () => {
    mockedApiClient.mockResolvedValue({ unexpected: 'payload' });

    renderPage();

    // No throw: the plate falls back to its empty state instead of blowing up.
    await waitFor(() => {
      expect(screen.getAllByText(/aucun territoire relevé/i).length).toBeGreaterThan(0);
    });
  });
});

describe("LoreWorldMapPage — carte d'exemple", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  // Mesuré en production les 5 et 6 septembre 2026 : le graphe Neo4j n'étant
  // pas peuplé, Louvain rend zéro communauté et le repli d'exemple atteint le
  // cache servi. La page présentait alors sept communautés inventées comme une
  // analyse du catalogue, sans rien dire. Le backend les marque désormais
  // `is_placeholder` ; encore faut-il que le visiteur le lise.
  it("avertit le visiteur quand la carte est une carte d'exemple", async () => {
    mockedApiClient.mockResolvedValue([
      {
        id: 'community_dark_fantasy',
        name: 'Communauté Dark Fantasy & Seinen',
        summary: 'Un résumé codé en dur.',
        entities: ['Berserk'],
        is_placeholder: true,
      },
    ]);

    renderPage();

    expect(await screen.findByRole('status', { name: /exemple/i })).toBeInTheDocument();
  });

  it("n'avertit pas quand la carte est réelle", async () => {
    mockedApiClient.mockResolvedValue([
      { id: 'community_0', name: 'Communauté Anime', summary: 'Un résumé.', entities: ['Naruto'] },
    ]);

    renderPage();

    expect(await screen.findAllByText('Communauté Anime')).not.toHaveLength(0);
    expect(screen.queryByRole('status', { name: /exemple/i })).not.toBeInTheDocument();
  });
});
