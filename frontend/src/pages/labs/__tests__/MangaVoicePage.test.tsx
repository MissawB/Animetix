import '@testing-library/jest-dom';
import React from 'react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import MangaVoicePage from '../MangaVoicePage';
import { apiClient } from '../../../utils/apiClient';

vi.mock('../../../utils/apiClient', () => ({ apiClient: vi.fn() }));
const mockedApiClient = vi.mocked(apiClient);

/**
 * `MangaVoicePage` n'avait aucun fichier de test. Ajouté avec Task 10 : la
 * page lit `/api/v1/labs/availability/` et, quand le moteur `manga-voice`
 * est explicitement indisponible, remplace le script du dialogue (et son
 * bouton de génération) par un état honnête plutôt que de laisser croire à
 * un moteur prêt qui rendrait un 503 au premier essai.
 */
const repondreSelon = (reponses: Record<string, unknown>) => {
  mockedApiClient.mockImplementation((url: string) => {
    const cle = Object.keys(reponses).find((prefixe) => url.startsWith(prefixe));
    if (!cle) return Promise.reject(new Error(`appel inattendu : ${url}`));
    return Promise.resolve(reponses[cle]);
  });
};

const URL_DISPONIBILITE = '/api/v1/labs/availability/';
const URL_SEIYUU = '/api/v1/labs/audio/seiyuu/';

const renderPage = () => {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MangaVoicePage />
    </QueryClientProvider>,
  );
};

describe('MangaVoicePage — disponibilité du moteur', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('dit la raison et retire le bouton de génération quand le moteur est indisponible', async () => {
    repondreSelon({
      [URL_DISPONIBILITE]: {
        'manga-voice': { available: false, reason: 'aucun moteur configure pour clone_voice' },
      },
      [URL_SEIYUU]: { results: [] },
    });
    renderPage();

    await screen.findByText(/aucun moteur configure pour clone_voice/);
    expect(
      screen.queryByRole('button', { name: /g[eé]n[eé]rer le dubbing/i }),
    ).not.toBeInTheDocument();
  });

  it('garde le script et son bouton quand le moteur est explicitement disponible', async () => {
    repondreSelon({
      [URL_DISPONIBILITE]: { 'manga-voice': { available: true, reason: null } },
      [URL_SEIYUU]: { results: [] },
    });
    renderPage();

    expect(
      await screen.findByRole('button', { name: /g[eé]n[eé]rer le dubbing/i }),
    ).toBeInTheDocument();
  });
});
