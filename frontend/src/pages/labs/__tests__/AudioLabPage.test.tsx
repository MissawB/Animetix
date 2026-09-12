import '@testing-library/jest-dom';
import { render, screen } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import React from 'react';
import { MemoryRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';

const seiyuu = {
  id: 1,
  name: 'Mamoru Miyano',
  language: 'japanese',
  origin: 'dataset',
  roles: 'Light Yagami',
  definition: 'Legendary seiyuu.',
  sample_url: 'http://example.test/sample.wav',
};

vi.mock('../../../features/labs/hooks/useAudioLab', () => ({
  useAudioLab: () => ({
    data: null,
    loading: false,
    processAudio: vi.fn(),
    searchSeiyuu: vi.fn(),
    ingestVoice: vi.fn(),
    seiyuuResults: [seiyuu],
    isSearchingSeiyuu: false,
    isIngestingVoice: false,
  }),
}));

vi.mock('../../../features/labs/hooks/useQuickIngestForm', () => ({
  useQuickIngestForm: () => ({
    toggle: vi.fn(),
    isOpen: false,
    submit: vi.fn(),
    name: '',
    setName: vi.fn(),
    language: 'japanese',
    setLanguage: vi.fn(),
    source: '',
    setSource: vi.fn(),
    error: null,
    close: vi.fn(),
  }),
}));

// `useLabsAvailability` (Task 10) appelle `apiClient` — cette page ne le
// faisait pas elle-même auparavant (tout passe par `useAudioLab`, mocké
// ci-dessus), d'où ce mock ajouté pour ce seul appel.
vi.mock('../../../utils/apiClient', () => ({ apiClient: vi.fn() }));

import AudioLabPage from '../AudioLabPage';
import { apiClient } from '../../../utils/apiClient';

const mockedApiClient = vi.mocked(apiClient);

const renderPage = () => {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>
        <AudioLabPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
};

describe('AudioLabPage', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockedApiClient.mockResolvedValue({});
  });

  it('renders the recording panel, voice database with a seiyuu card, and the guide', () => {
    renderPage();

    // Recording panel — idle status
    expect(screen.getByText(/Prêt à enregistrer/i)).toBeInTheDocument();
    // Voice Database sidebar heading
    expect(screen.getByText(/Database/)).toBeInTheDocument();
    // A seiyuu profile card (from the mocked results)
    expect(screen.getByText('Mamoru Miyano')).toBeInTheDocument();
    // Guide section
    expect(screen.getByText(/Guide de la Forge Vocale/i)).toBeInTheDocument();
  });
});

describe('AudioLabPage — disponibilité du moteur', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('dit la raison et retire la forge vocale quand le moteur est indisponible', async () => {
    mockedApiClient.mockResolvedValue({
      audio: { available: false, reason: 'aucun moteur configure pour clone_voice' },
    });
    renderPage();

    await screen.findByText(/aucun moteur configure pour clone_voice/);
    expect(
      screen.queryByRole('button', { name: /synth[eé]tiser|generate/i }),
    ).not.toBeInTheDocument();
  });

  it('garde la forge vocale quand le moteur est explicitement disponible', async () => {
    mockedApiClient.mockResolvedValue({ audio: { available: true, reason: null } });
    renderPage();

    // Le panneau de synthèse reste : le champ de saisie de la Forge est présent.
    expect(await screen.findByText(/Prêt à enregistrer/i)).toBeInTheDocument();
  });
});
