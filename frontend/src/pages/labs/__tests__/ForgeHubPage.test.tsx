import React from 'react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router-dom';
import ForgeHubPage from '../ForgeHubPage';
import { creativeLabs } from '../labHubData';
import { apiClient } from '../../../utils/apiClient';

// react-i18next is mocked globally (t returns the key) in vitest setup.

vi.mock('../../../utils/apiClient', () => ({ apiClient: vi.fn() }));
const mockedApiClient = vi.mocked(apiClient);

vi.mock('framer-motion', () => ({
  motion: {
    div: ({
      children,
      ...props
    }: React.PropsWithChildren<React.HTMLAttributes<HTMLDivElement>>) => (
      <div {...props}>{children}</div>
    ),
    button: ({
      children,
      ...props
    }: React.PropsWithChildren<React.ButtonHTMLAttributes<HTMLButtonElement>>) => (
      <button {...props}>{children}</button>
    ),
  },
  AnimatePresence: ({ children }: React.PropsWithChildren<unknown>) => <>{children}</>,
}));

const renderPage = () => {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>
        <ForgeHubPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
};

describe('ForgeHubPage', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockedApiClient.mockResolvedValue({});
  });

  it('renders the four category relics', () => {
    renderPage();
    expect(screen.getByLabelText('forge_hub.categories.narrative.title')).toBeInTheDocument();
    expect(screen.getByLabelText('forge_hub.categories.visual.title')).toBeInTheDocument();
    expect(screen.getByLabelText('forge_hub.categories.audio.title')).toBeInTheDocument();
    expect(screen.getByLabelText('forge_hub.categories.experimental.title')).toBeInTheDocument();
  });

  it('renders the localized title and description keys', () => {
    renderPage();
    expect(screen.getByText('forge_hub.description')).toBeInTheDocument();
  });

  it('keeps the overlay closed initially', () => {
    renderPage();
    expect(screen.queryByLabelText('Fermer')).not.toBeInTheDocument();
  });

  it('opens the lab overlay when a category is selected', () => {
    renderPage();
    fireEvent.click(screen.getByLabelText('forge_hub.categories.visual.title'));
    expect(screen.getByLabelText('Fermer')).toBeInTheDocument();
    // visual category labs include the Manga Lab entry
    expect(screen.getByText('Manga Lab')).toBeInTheDocument();
  });

  it('closes the overlay via the close button', () => {
    renderPage();
    fireEvent.click(screen.getByLabelText('forge_hub.categories.narrative.title'));
    expect(screen.getByText('Forge de Réalité')).toBeInTheDocument();
    fireEvent.click(screen.getByLabelText('Fermer'));
    expect(screen.queryByLabelText('Fermer')).not.toBeInTheDocument();
  });

  // Garde-fou : ce hub est le seul chemin vers les labs créatifs. Un lab sans
  // catégorie tombe hors de la grille et redevient injoignable au clic.
  it('files every creative lab under a Forge category', () => {
    expect(creativeLabs.filter((lab) => !lab.category).map((lab) => lab.id)).toEqual([]);
  });

  it('surfaces every lab of the creative catalogue', () => {
    for (const category of ['narrative', 'visual', 'audio', 'experimental'] as const) {
      const { unmount } = renderPage();
      fireEvent.click(screen.getByLabelText(`forge_hub.categories.${category}.title`));
      for (const lab of creativeLabs.filter((entry) => entry.category === category)) {
        expect(document.querySelector(`a[href="${lab.url}"]`)).toBeInTheDocument();
      }
      unmount();
    }
  });

  it('offers the two other hubs among the experimental relics', () => {
    // Le tiroir ne lie plus que ce hub : Research et Insight n'ont pas
    // d'autre porte au clic que celle-ci (et le plan du site du footer).
    renderPage();
    fireEvent.click(screen.getByLabelText('forge_hub.categories.experimental.title'));
    expect(document.querySelector('a[href="/lab/cognition-hub/"]')).toBeInTheDocument();
    expect(document.querySelector('a[href="/lab/"]')).toBeInTheDocument();
  });

  it('marque Indisponible le seul lab que la disponibilité dit faux', async () => {
    mockedApiClient.mockResolvedValue({
      'voice-lab': { available: false, reason: 'aucun moteur configure pour clone_voice' },
    });
    renderPage();

    // voice-lab vit dans le rayon audio, comme soundscape et speech-to-speech.
    fireEvent.click(screen.getByLabelText('forge_hub.categories.audio.title'));

    // Le badge n'apparaît qu'après résolution de la requête de disponibilité :
    // attendre le texte « Indisponible » lui-même, pas seulement la carte
    // (déjà là au premier rendu, avant que le drapeau ne soit connu).
    const badge = await screen.findByText('Indisponible');
    const carteVoiceLab = screen.getByText('Voice Lab').closest('a');
    expect(carteVoiceLab).not.toBeNull();
    expect(carteVoiceLab).toHaveAttribute('href', '/lab/voice/');
    expect(carteVoiceLab?.textContent).toMatch(/Indisponible/);
    // La raison voyage en info-bulle native sur le badge, pas seulement
    // dans le drapeau de données.
    expect(badge).toHaveAttribute('title', 'aucun moteur configure pour clone_voice');

    const carteSoundscape = screen.getByText('Soundscape Lab').closest('a');
    expect(carteSoundscape?.textContent).not.toMatch(/Indisponible/);
  });
});
