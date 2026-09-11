import '@testing-library/jest-dom';
import React from 'react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import VoiceLabPage from '../VoiceLabPage';
import { apiClient } from '../../../utils/apiClient';

vi.mock('../../../utils/apiClient', () => ({ apiClient: vi.fn() }));
const mockedApiClient = vi.mocked(apiClient);

/**
 * `VoiceLabPage` n'avait aucun fichier de test. Ajouté avec Task 10 : la
 * page lit `/api/v1/labs/availability/` et, quand le moteur `voice-lab` est
 * explicitement indisponible, remplace les réglages de synthèse (et leur
 * bouton) par un état honnête.
 */
const renderPage = () => {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <VoiceLabPage />
    </QueryClientProvider>,
  );
};

describe('VoiceLabPage — disponibilité du moteur', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('dit la raison et retire le bouton de synthèse quand le moteur est indisponible', async () => {
    mockedApiClient.mockResolvedValue({
      'voice-lab': { available: false, reason: 'aucun moteur configure pour clone_voice' },
    });
    renderPage();

    await screen.findByText(/aucun moteur configure pour clone_voice/);
    expect(screen.queryByRole('button', { name: /synth[eé]tiser/i })).not.toBeInTheDocument();
  });

  it('garde les réglages et le bouton quand le moteur est explicitement disponible', async () => {
    mockedApiClient.mockResolvedValue({ 'voice-lab': { available: true, reason: null } });
    renderPage();

    expect(await screen.findByRole('button', { name: /synth[eé]tiser/i })).toBeInTheDocument();
  });
});
