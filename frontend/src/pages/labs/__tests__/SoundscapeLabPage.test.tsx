import '@testing-library/jest-dom';
import React from 'react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import SoundscapeLabPage from '../SoundscapeLabPage';
import { apiClient } from '../../../utils/apiClient';

vi.mock('../../../utils/apiClient', () => ({ apiClient: vi.fn() }));
const mockedApiClient = vi.mocked(apiClient);

/**
 * `SoundscapeLabPage` n'avait aucun fichier de test. Ajouté avec Task 10 :
 * la page lit `/api/v1/labs/availability/` et, quand le moteur `soundscape`
 * est explicitement indisponible, remplace l'orchestrateur audio (upload +
 * bouton de génération) par un état honnête.
 */
const renderPage = () => {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <SoundscapeLabPage />
    </QueryClientProvider>,
  );
};

describe('SoundscapeLabPage — disponibilité du moteur', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('dit la raison et retire le bouton de génération quand le moteur est indisponible', async () => {
    mockedApiClient.mockResolvedValue({
      soundscape: { available: false, reason: 'aucun moteur configure pour clone_voice' },
    });
    renderPage();

    await screen.findByText(/aucun moteur configure pour clone_voice/);
    expect(
      screen.queryByRole('button', { name: /g[eé]n[eé]rer l'ambiance/i }),
    ).not.toBeInTheDocument();
  });

  it("garde l'orchestrateur et son bouton quand le moteur est explicitement disponible", async () => {
    mockedApiClient.mockResolvedValue({ soundscape: { available: true, reason: null } });
    renderPage();

    expect(
      await screen.findByRole('button', { name: /g[eé]n[eé]rer l'ambiance/i }),
    ).toBeInTheDocument();
  });
});
