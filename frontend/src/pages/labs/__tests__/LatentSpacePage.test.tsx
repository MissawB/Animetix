import React from 'react';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router-dom';
import LatentSpacePage from '../LatentSpacePage';
import { apiClient } from '../../../utils/apiClient';

vi.mock('../../../utils/apiClient', () => ({
  apiClient: vi.fn(),
}));

vi.mock('../../../components/LazyPlot', () => ({
  // Le tracé est un canvas WebGL : le mock rend un bouton par point pour que
  // le clic « Plotly » (customdata) soit reproductible en test.
  default: ({
    data,
    onClick,
  }: {
    data: Array<{ customdata?: unknown[] }>;
    onClick?: (e: unknown) => void;
  }) => (
    <div>
      Mocked 3D Latent Plot
      {(data?.[0]?.customdata ?? []).map((item, i) => (
        <button
          key={i}
          type="button"
          onClick={() => onClick?.({ points: [{ customdata: item, pointNumber: i }] })}
        >
          point {i}
        </button>
      ))}
    </div>
  ),
}));

const renderPage = () => {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter>
        <LatentSpacePage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
};

describe('LatentSpacePage', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('renders loading state initially', () => {
    vi.mocked(apiClient).mockImplementation(() => new Promise(() => {}));
    renderPage();
    expect(screen.getByText(/Projection Dimensionnelle/i)).toBeInTheDocument();
  });

  it('renders plot and controls when data is loaded', async () => {
    vi.mocked(apiClient).mockResolvedValue([
      { x: 1, y: 2, z: 3, title: 'Naruto', category: 'Shonen' },
    ]);

    renderPage();

    await waitFor(() => {
      expect(screen.getByText('Mocked 3D Latent Plot')).toBeInTheDocument();
    });
  });

  it('does not offer an axis that has no collection behind it', async () => {
    // « Scénario » servait l'artefact d'un AUTRE espace (2026-09-21) : aucune
    // collection `*_plot` n'existe. L'axe n'est proposé que s'il a des données.
    renderPage();
    await screen.findByRole('combobox', { name: /axe|axis/i });
    expect(screen.queryByRole('option', { name: /sc[ée]nario/i })).not.toBeInTheDocument();
    expect(screen.getByRole('option', { name: /th[ée]matique|thematic/i })).toBeInTheDocument();
    expect(screen.getByRole('option', { name: /visuel|visual/i })).toBeInTheDocument();
  });

  it('shows the synopsis of the selected point', async () => {
    // « il manque encore les synopsis » (2026-09-21) : le point porte un
    // extrait de sa description depuis la base ; la fiche du point l'affiche.
    vi.mocked(apiClient).mockResolvedValue([
      {
        x: 1,
        y: 2,
        z: 3,
        title: 'Monster',
        category: 'Anime',
        description: 'Un chirurgien sauve un enfant qui deviendra un monstre.',
      },
    ]);

    renderPage();
    fireEvent.click(await screen.findByRole('button', { name: 'point 0' }));

    expect(
      await screen.findByText('Un chirurgien sauve un enfant qui deviendra un monstre.'),
    ).toBeInTheDocument();
  });
});
