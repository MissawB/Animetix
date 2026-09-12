import React from 'react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router-dom';
import LabHubPage from '../LabHubPage';
import { apiClient } from '../../../utils/apiClient';

vi.mock('../../../utils/apiClient', () => ({ apiClient: vi.fn() }));
const mockedApiClient = vi.mocked(apiClient);

const renderPage = () => {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>
        <LabHubPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
};

describe('LabHubPage', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockedApiClient.mockResolvedValue({});
  });

  it('renders the header', () => {
    renderPage();
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent(/RESEARCH/i);
  });

  it('renders the main lab cards', () => {
    renderPage();
    expect(screen.getByText('Quantum Cognition')).toBeInTheDocument();
    // The Creative Labs and Insight Labs sections have been removed, so their
    // cards (e.g. Manga Lab, Archetype Nexus) are intentionally no longer shown.
    expect(screen.queryByText('Manga Lab')).not.toBeInTheDocument();
    expect(screen.queryByText('Archetype Nexus')).not.toBeInTheDocument();
  });

  it('renders links pointing to lab routes', () => {
    renderPage();
    const quantumLink = screen.getByText('Quantum Cognition').closest('a');
    expect(quantumLink).toHaveAttribute('href', '/lab/quantum/');
  });

  it('renders the catalogue secondary link for multiverse', () => {
    const { container } = renderPage();
    const catalogue = container.querySelector('a[href="/multiverse/catalog/"]');
    expect(catalogue).toBeInTheDocument();
    expect(catalogue).toHaveTextContent(/Catalogue/i);
  });

  it('no longer links to the removed forge/cognition hubs', () => {
    const { container } = renderPage();
    expect(container.querySelector('a[href="/lab/forge-hub/"]')).not.toBeInTheDocument();
    expect(container.querySelector('a[href="/lab/cognition-hub/"]')).not.toBeInTheDocument();
  });

  it('marque Indisponible la seule carte que la disponibilité dit fausse', async () => {
    // NB : les protocoles affichés ici (labHubData.labs, le noyau cognitif)
    // ne recoupent pas les 9 ids de `/api/v1/labs/availability/` (les labos
    // « lourds » manga/audio/vidéo… vivent dans `creativeLabs`, exposés par
    // ForgeHubPage, pas cette grille). On vérifie donc le câblage générique
    // avec un id réellement présent ici ('swarm') plutôt que 'voice-lab'.
    mockedApiClient.mockResolvedValue({
      swarm: { available: false, reason: 'aucun moteur' },
    });
    renderPage();

    // Le badge n'apparaît qu'après résolution de la requête de disponibilité :
    // attendre le texte « Indisponible » lui-même, pas seulement la carte
    // (déjà là au premier rendu, avant que le drapeau ne soit connu).
    await screen.findByText(/Indisponible/);
    const carteIndisponible = screen.getByText('Swarm Intelligence').closest('a');
    expect(carteIndisponible).not.toBeNull();
    expect(carteIndisponible).toHaveAttribute('href', expect.stringContaining('/lab/'));
    expect(carteIndisponible?.textContent).toMatch(/Indisponible/);

    const carteQuantum = screen.getByText('Quantum Cognition').closest('a');
    expect(carteQuantum?.textContent).not.toMatch(/Indisponible/);
  });
});
